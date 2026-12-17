import streamlit as str_lit
import streamlit as st
import streamlit.components.v1 as components
import psycopg2
import pandas as pd
import os
import io
from datetime import datetime

# ---------------------------------------------------------
# PAGE CONFIGURATION
# ---------------------------------------------------------
st.set_page_config(
    page_title="R-TECH COMPUTER CENTER POS SYSTEM",
    page_icon="💻",
    layout="wide"
)

# ---------------------------------------------------------
# DATABASE CONNECTION (SUPABASE / POSTGRESQL URI)
# ---------------------------------------------------------
def get_db_connection():
    database_url = None
    try:
        if "supabase" in st.secrets and "url" in st.secrets["supabase"]:
            database_url = st.secrets["supabase"]["url"]
    except Exception:
        pass

    if not database_url:
        database_url = os.environ.get("DATABASE_URL") or "postgresql://postgres.ylwczrmidyndkvhgnblg:IzoMeELhcSr4Uhq5@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres"

    if not database_url:
        st.error("🚨 **Database Configuration Error:** Kulang o walang laman ang iyong `DATABASE_URL` sa Render Environment Variables!")
        st.info("Pumunta sa iyong **Render Dashboard > Environment**, gumawa ng variable na may pangalang **`DATABASE_URL`**, at ilagay ang buong URI connection string mula sa iyong Supabase database.")
        st.stop()

    try:
        conn = psycopg2.connect(database_url)
        return conn
    except Exception as e:
        st.error(f"🚨 **Database Connection Failed:** {e}")
        st.info("Tip: Siguraduhing ginagamit mo ang Supabase **Connection Pooler URL (Port 6543)** upang maiwasan ang IPv6 network issues sa Render.")
        st.stop()

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS items (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER DEFAULT -1,
            barcode TEXT UNIQUE
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sales (
            id SERIAL PRIMARY KEY,
            date_time TEXT NOT NULL,
            si_number TEXT,
            customer_name TEXT,
            total REAL NOT NULL
        )
    ''')
    
    # Safe column migrations and constraint fixes if table already exists
    try:
        cursor.execute("ALTER TABLE sales ADD COLUMN IF NOT EXISTS si_number TEXT;")
        cursor.execute("ALTER TABLE sales ADD COLUMN IF NOT EXISTS customer_name TEXT;")
        cursor.execute("ALTER TABLE sales ALTER COLUMN cash DROP NOT NULL;")
        cursor.execute("ALTER TABLE sales ALTER COLUMN change_amount DROP NOT NULL;")
        conn.commit()
    except Exception:
        conn.rollback()
     
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sales_details (
            id SERIAL PRIMARY KEY,
            sale_id INTEGER REFERENCES sales(id),
            item_name TEXT,
            price REAL,
            quantity INTEGER,
            subtotal REAL
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    ''')

    cursor.execute("SELECT COUNT(*) FROM items")
    if cursor.fetchone()[0] == 0:
        default_items = [
            ("B&W Print (per page)", "Services", 5.00, -1, None),
            ("Color Print (per page)", "Services", 10.00, -1, None),
            ("Document Scanning", "Services", 15.00, -1, None),
            ("Lamination (per doc)", "Services", 30.00, -1, None),
            ("Rush ID Picture", "Services", 100.00, -1, None),
            ("Format Laptop/PC", "Services", 500.00, -1, None),
            ("Pancit Canton", "Inventory", 25.00, 50, "480001234567"),
            ("Cobra Energy Drink", "Inventory", 35.00, 30, "480001234568"),
            ("Mineral Water 500ml", "Inventory", 15.00, 40, "480001234569")
        ]
        cursor.executemany("INSERT INTO items (name, category, price, stock, barcode) VALUES (%s, %s, %s, %s, %s)", default_items)
        conn.commit()
    conn.close()

# ---------------------------------------------------------
# CATEGORIES LIST
# ---------------------------------------------------------
INVENTORY_CATEGORIES = sorted([
    "ACCESSORIES", "AMD Motherboard", "AMD Processor", "BROTHER INK",
    "BROTHER PRINTER", "CABLES", "CANON CARTRIDGE", "CANON INK",
    "CASING", "COMLINK", "CPU FAN", "DAHUA", "EPSON INK",
    "EPSON MAINTENANCE BOX", "EPSON PRINTER", "EXTERNAL CASE FOR SSD",
    "EXTERNAL DRIVE", "FLASH DRIVE", "HDD", "HDMI CABLE", "HEADPHONE",
    "HIKVISION", "HP INK", "Intel Motherboard", "Intel Processor",
    "Inventory", "KEYBOARD AND MOUSE", "LAPTOP CHARGER", "MICRO SD",
    "MONITOR", "POWER SUPPLY", "PROJECTOR & ACCESSORIES", "RAM",
    "RAM SODIMM", "SSD", "SPEAKER", "TAPO CCTV", "TPLINK", "UGREEN",
    "UPS", "WIFI ADAPTER"
], key=str.upper)

# ---------------------------------------------------------
# CACHED DATA FUNCTIONS (Strict ID Ascending Order)
# ---------------------------------------------------------
@st.cache_data
def load_settings():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT key, value FROM settings")
        rows = dict(cursor.fetchall())
    except Exception:
        conn.rollback()
        rows = {}
    conn.close()
    
    return {
        "store_name": rows.get("store_name", "R-TECH COMPUTER CENTER"),
        "tin_number": rows.get("tin_number", "123-456-789-00000"),
        "tax_rate_services": float(rows.get("tax_rate_services", 4.0)),
        "tax_rate_inventory": float(rows.get("tax_rate_inventory", 5.0))
    }

@st.cache_data
def load_services():
    conn = get_db_connection()
    df = pd.read_sql("SELECT id, name, price FROM items WHERE category='Services' ORDER BY id ASC", conn)
    conn.close()
    return df

@st.cache_data
def load_inventory():
    conn = get_db_connection()
    df = pd.read_sql("SELECT id, barcode, name, category, price, stock FROM items WHERE category != 'Services' ORDER BY id ASC", conn)
    conn.close()
    return df

@st.cache_data
def load_all_items():
    conn = get_db_connection()
    df = pd.read_sql("SELECT id, name, category, price, stock FROM items ORDER BY id ASC", conn)
    conn.close()
    return df

def save_setting_db(key, value):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO settings (key, value) VALUES (%s, %s)
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
    """, (key, str(value)))
    conn.commit()
    conn.close()
    st.cache_data.clear()

# ---------------------------------------------------------
# RUN INITIALIZATIONS & LOAD SETTINGS
# ---------------------------------------------------------
init_db()
settings = load_settings()

# ---------------------------------------------------------
# SESSION STATE INITIALIZATION
# ---------------------------------------------------------
if "cart" not in st.session_state:
    st.session_state.cart = []
if "barcode_input" not in st.session_state:
    st.session_state.barcode_input = ""
if "active_edit_serv_id" not in st.session_state:
    st.session_state.active_edit_serv_id = None
if "serv_edit_status_msg" not in st.session_state:
    st.session_state.serv_edit_status_msg = ""
if "active_edit_inv_id" not in st.session_state:
    st.session_state.active_edit_inv_id = None
if "inv_edit_status_msg" not in st.session_state:
    st.session_state.inv_edit_status_msg = ""

# ---------------------------------------------------------
# DIALOGS (MODALS)
# ---------------------------------------------------------
@st.dialog("⚙️ Tax & Store Settings")
def tax_settings_dialog():
    s = load_settings()
    store_name = st.text_input("Store Name", value=s["store_name"])
    tin_number = st.text_input("TIN Number", value=s["tin_number"])
    tax_serv = st.number_input("Services Tax Rate (%)", value=s["tax_rate_services"])
    tax_inv = st.number_input("Inventory Tax Rate (%)", value=s["tax_rate_inventory"])

    if st.button("💾 Save Settings", type="primary"):
        save_setting_db("store_name", store_name)
        save_setting_db("tin_number", tin_number)
        save_setting_db("tax_rate_services", tax_serv)
        save_setting_db("tax_rate_inventory", tax_inv)
        st.success("Settings saved successfully!")
        st.rerun()

@st.fragment
def _services_dialog_body():
    st.subheader("Add New Service")
    with st.form("service_form", clear_on_submit=True):
        s_name = st.text_input("Service Name")
        s_price = st.number_input("Price (₱)", min_value=0.0, step=1.0, value=0.0)
        submitted = st.form_submit_button("Add New Service")
        if submitted and s_name:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO items (name, category, price, stock, barcode) VALUES (%s, 'Services', %s, -1, NULL)",
                (s_name, s_price),
            )
            conn.commit()
            conn.close()
            st.cache_data.clear()
            st.session_state.serv_edit_status_msg = "✅ Service added to Supabase!"
            st.rerun(scope="fragment")

    st.divider()
    st.subheader("Edit / Delete Services")
    df_serv = load_services()

    if st.session_state.serv_edit_status_msg:
        st.success(st.session_state.serv_edit_status_msg)

    if not df_serv.empty:
        st.dataframe(df_serv, use_container_width=True, hide_index=True)

        service_options = {
            f"{row['name']} (ID: {row['id']} - ₱{row['price']:,.2f})": row["id"]
            for _, row in df_serv.iterrows()
        }
        option_labels = ["-- Search Service by Name --"] + list(service_options.keys())

        default_idx = 0
        if st.session_state.active_edit_serv_id in service_options.values():
            for idx_opt, lbl in enumerate(option_labels):
                if lbl != "-- Search Service by Name --" and service_options[lbl] == st.session_state.active_edit_serv_id:
                    default_idx = idx_opt
                    break

        def _on_serv_select_change():
            chosen = st.session_state.edit_serv_select
            if chosen != "-- Search Service by Name --":
                st.session_state.active_edit_serv_id = service_options[chosen]
            else:
                st.session_state.active_edit_serv_id = None
            st.session_state.serv_edit_status_msg = ""

        st.selectbox(
            "Search & Select Service to Edit",
            options=option_labels,
            index=default_idx,
            key="edit_serv_select",
            on_change=_on_serv_select_change,
        )

        active_id = st.session_state.active_edit_serv_id
        if active_id is not None and active_id in df_serv["id"].values:
            selected_row = df_serv[df_serv["id"] == active_id].iloc[0]
            with st.form(f"edit_serv_form_{active_id}"):
                st.caption(
                    f"Editing Service ID: **{int(selected_row['id'])}** — Mananatiling bukas ang Manage Services dialog at edit form pagkatapos mag-Update."
                )
                e_id = st.number_input("Edit Service ID", value=int(selected_row["id"]), min_value=1, step=1)
                e_name = st.text_input("Edit Service Name", value=selected_row["name"])
                e_price = st.number_input("Edit Price (₱)", value=float(selected_row["price"]), min_value=0.0, step=1.0)

                col_upd, col_cls = st.columns([2, 1])
                with col_upd:
                    update_sub = st.form_submit_button("💾 Update Service", type="primary", use_container_width=True)
                with col_cls:
                    close_edit_sub = st.form_submit_button("✖️ Close Edit Form", use_container_width=True)

                if update_sub:
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    cursor.execute(
                        "UPDATE items SET id=%s, name=%s, price=%s WHERE id=%s",
                        (int(e_id), e_name, float(e_price), int(active_id)),
                    )
                    conn.commit()
                    conn.close()
                    st.cache_data.clear()
                    st.session_state.active_edit_serv_id = int(e_id)
                    st.session_state.serv_edit_status_msg = (
                        f"✅ Na-update ang service '{e_name}'! Nananatiling bukas ang Manage Services dialog."
                    )
                    st.rerun(scope="fragment")

                if close_edit_sub:
                    st.session_state.active_edit_serv_id = None
                    st.session_state.serv_edit_status_msg = ""
                    st.rerun(scope="fragment")

        st.divider()
        del_serv_label = st.selectbox(
            "Search & Select Service to Delete",
            options=["-- Search Service by Name --"] + list(service_options.keys()),
            key="del_serv_select",
        )
        if del_serv_label != "-- Search Service by Name --" and st.button("🗑️ Delete Selected Service"):
            del_id = service_options[del_serv_label]
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM items WHERE id=%s", (int(del_id),))
            conn.commit()
            conn.close()
            st.cache_data.clear()
            if st.session_state.active_edit_serv_id == del_id:
                st.session_state.active_edit_serv_id = None
                st.session_state.serv_edit_status_msg = ""
            st.session_state.serv_edit_status_msg = "🗑️ Service deleted."
            st.rerun(scope="fragment")

@st.dialog("🖨️ Manage Services", width="large")
def services_manager_dialog():
    _services_dialog_body()

@st.fragment
def _inventory_dialog_body():
    st.subheader("Add New Inventory Item")
    with st.form("inventory_form", clear_on_submit=True):
        i_name = st.text_input("Item Name")
        i_category = st.selectbox("Category", options=INVENTORY_CATEGORIES)
        i_price = st.number_input("Price (₱)", min_value=0.0, step=1.0, value=0.0)
        i_stock = st.number_input("Stock Quantity", min_value=-1, step=1, value=0)
        i_barcode = st.text_input("Barcode (Optional)")
        submitted = st.form_submit_button("Add Inventory Item")
        if submitted and i_name:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO items (name, category, price, stock, barcode) VALUES (%s, %s, %s, %s, %s)",
                (i_name, i_category, i_price, i_stock, i_barcode if i_barcode else None),
            )
            conn.commit()
            conn.close()
            st.cache_data.clear()
            st.session_state.inv_edit_status_msg = "✅ Inventory item added to Supabase!"
            st.rerun(scope="fragment")

    st.divider()
    st.subheader("Edit / Delete Inventory ")
    df_inv = load_inventory()

    if st.session_state.inv_edit_status_msg:
        st.success(st.session_state.inv_edit_status_msg)

    if not df_inv.empty:
        st.dataframe(df_inv, use_container_width=True, hide_index=True)

        inv_options = {
            f"[{row['category']}] {row['name']} (ID: {row['id']} - ₱{row['price']:,.2f})": row["id"]
            for _, row in df_inv.iterrows()
        }
        inv_option_labels = ["-- Search Item by Name --"] + list(inv_options.keys())

        default_inv_idx = 0
        if st.session_state.active_edit_inv_id in inv_options.values():
            for idx_opt, lbl in enumerate(inv_option_labels):
                if lbl != "-- Search Item by Name --" and inv_options[lbl] == st.session_state.active_edit_inv_id:
                    default_inv_idx = idx_opt
                    break

        def _on_inv_select_change():
            chosen = st.session_state.edit_inv_select
            if chosen != "-- Search Item by Name --":
                st.session_state.active_edit_inv_id = inv_options[chosen]
            else:
                st.session_state.active_edit_inv_id = None
            st.session_state.inv_edit_status_msg = ""

        st.selectbox(
            "Search & Select Inventory Item to Edit",
            options=inv_option_labels,
            index=default_inv_idx,
            key="edit_inv_select",
            on_change=_on_inv_select_change,
        )

        active_inv_id = st.session_state.active_edit_inv_id
        if active_inv_id is not None and active_inv_id in df_inv["id"].values:
            selected_inv_row = df_inv[df_inv["id"] == active_inv_id].iloc[0]
            with st.form(f"edit_inv_form_{active_inv_id}"):
                st.caption(
                    f"Editing Item ID: **{int(selected_inv_row['id'])}** — Mananatiling bukas ang Manage Inventory dialog at edit form pagkatapos mag-Update."
                )
                ei_id = st.number_input("Edit Item ID", value=int(selected_inv_row["id"]), min_value=1, step=1)
                ei_name = st.text_input("Edit Item Name", value=selected_inv_row["name"])

                current_cat = selected_inv_row["category"]
                cat_index = INVENTORY_CATEGORIES.index(current_cat) if current_cat in INVENTORY_CATEGORIES else 0
                ei_category = st.selectbox("Edit Category", options=INVENTORY_CATEGORIES, index=cat_index)

                ei_price = st.number_input("Edit Price (₱)", value=float(selected_inv_row["price"]), min_value=0.0, step=1.0)

                initial_stock = int(selected_inv_row["stock"])
                ei_stock = st.number_input("Edit Stock", value=initial_stock, min_value=-1, step=1)

                current_bc = selected_inv_row["barcode"]
                ei_barcode = st.text_input("Edit Barcode", value=str(current_bc) if pd.notna(current_bc) else "")

                col_upd, col_cls = st.columns([2, 1])
                with col_upd:
                    update_inv_sub = st.form_submit_button("💾 Update Inventory Item", type="primary", use_container_width=True)
                with col_cls:
                    close_inv_edit_sub = st.form_submit_button("✖️ Close Edit Form", use_container_width=True)

                if update_inv_sub:
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    cursor.execute(
                        "UPDATE items SET id=%s, name=%s, category=%s, price=%s, stock=%s, barcode=%s WHERE id=%s",
                        (
                            int(ei_id),
                            ei_name,
                            ei_category,
                            float(ei_price),
                            int(ei_stock),
                            ei_barcode if ei_barcode else None,
                            int(active_inv_id),
                        ),
                    )
                    conn.commit()
                    conn.close()
                    st.cache_data.clear()
                    st.session_state.active_edit_inv_id = int(ei_id)
                    st.session_state.inv_edit_status_msg = (
                        f"✅ Na-update ang item '{ei_name}'! Nananatiling bukas ang Manage Inventory dialog."
                    )
                    st.rerun(scope="fragment")

                if close_inv_edit_sub:
                    st.session_state.active_edit_inv_id = None
                    st.session_state.inv_edit_status_msg = ""
                    st.rerun(scope="fragment")

        st.divider()
        del_inv_label = st.selectbox(
            "Search & Select Inventory Item to Delete",
            options=["-- Search Item by Name --"] + list(inv_options.keys()),
            key="del_inv_select",
        )
        if del_inv_label != "-- Search Item by Name --" and st.button("🗑️ Delete Selected Item", key="btn_del_inv"):
            del_inv_id = inv_options[del_inv_label]
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM items WHERE id=%s", (int(del_inv_id),))
            conn.commit()
            conn.close()
            st.cache_data.clear()
            if st.session_state.active_edit_inv_id == del_inv_id:
                st.session_state.active_edit_inv_id = None
                st.session_state.inv_edit_status_msg = ""
            st.session_state.inv_edit_status_msg = "🗑️ Item deleted."
            st.rerun(scope="fragment")

@st.dialog("📦 Manage Inventory", width="large")
def inventory_manager_dialog():
    _inventory_dialog_body()

@st.dialog("🏷️ Edit Item Discount")
def edit_discount_dialog(index, item):
    st.write(f"Editing discount for: **{item['name']}**")
    dtype = st.selectbox("Discount Type", options=["none", "percentage", "fixed"], index=["none", "percentage", "fixed"].index(item['discount_type']))
    val = st.number_input("Discount Value (% or ₱)", value=float(item['discount_value']))

    if st.button("Apply Discount"):
        st.session_state.cart[index]['discount_type'] = dtype
        st.session_state.cart[index]['discount_value'] = val if dtype != 'none' else 0.0
        st.success("Discount applied!")
        st.rerun()

@st.dialog("🖨️ Receipt Preview & Print", width="medium")
def receipt_preview_dialog(receipt_text):
    html_receipt = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            body {{
                font-family: 'Courier New', Courier, monospace;
                background-color: #ffffff;
                color: #000000;
                margin: 0;
                padding: 10px;
                display: flex;
                flex-direction: column;
                align-items: center;
            }}
            .receipt-box {{
                background: #ffffff;
                padding: 10px;
                width: 100%;
                max-width: 320px;
                white-space: pre-wrap;
                font-size: 13px;
                line-height: 1.2;
            }}
            .print-btn {{
                display: block;
                width: 100%;
                max-width: 320px;
                padding: 12px;
                background-color: #ff4b4b;
                color: white;
                border: none;
                border-radius: 6px;
                font-size: 16px;
                font-weight: bold;
                cursor: pointer;
                margin-top: 15px;
                text-align: center;
            }}
            .print-btn:hover {{
                background-color: #e03e3e;
            }}
            @media print {{
                body * {{
                    visibility: hidden;
                }}
                .receipt-box, .receipt-box * {{
                    visibility: visible;
                }}
                .receipt-box {{
                    position: absolute;
                    left: 0;
                    top: 0;
                    width: 100%;
                    border: none;
                    padding: 0;
                }}
                .print-btn {{
                    display: none;
                }}
            }}
        </style>
    </head>
    <body>
        <div class="receipt-box">{receipt_text}</div>
        <button class="print-btn" onclick="window.print()">🖨️ Print to Any Printer</button>
    </body>
    </html>
    """
    components.html(html_receipt, height=450, scrolling=True)
    
    st.download_button(
        "📥 Download Receipt Text File", 
        data=receipt_text, 
        file_name=f"receipt_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt", 
        mime="text/plain"
    )

# ---------------------------------------------------------
# MAIN HEADER BAR
# ---------------------------------------------------------
header_col1, header_col2, header_col3 = st.columns([0.6, 2.4, 2])

with header_col1:
    try:
        st.image("RTECH Logo.png", width=65)
    except Exception:
        st.markdown("### 💻")

with header_col2:
    st.markdown(f"## {settings['store_name']}")
    st.caption(f"TIN: {settings['tin_number']} | Services Tax: {settings['tax_rate_services']}% | Inventory Tax: {settings['tax_rate_inventory']}%")

with header_col3:
    b1, b2, b3 = st.columns(3)
    with b1:
        if st.button("⚙️ Settings"):
            tax_settings_dialog()
    with b2:
        if st.button("🖨️ Services"):
            services_manager_dialog()
    with b3:
        if st.button("📦 Inventory"):
            inventory_manager_dialog()

st.divider()

# ---------------------------------------------------------
# CORE APP LAYOUT (SPLIT SCREEN: CATALOG & CART)
# ---------------------------------------------------------
left_col, right_col = st.columns([1.3, 1])

with left_col:
    st.markdown("### 🔍 Search & Add to Cart")
    df_all_items = load_all_items()

    if not df_all_items.empty:
        item_options = [f"[{row['category']}] {row['name']} - ₱{row['price']:,.2f}" for _, row in df_all_items.iterrows()]
        selected_item_str = st.selectbox("Hanapin ang Item o Service", options=["-- Piliin o I-type ang Item --"] + item_options, key="quick_search_item")
        
        if selected_item_str != "-- Piliin o I-type ang Item --":
            selected_row = df_all_items.iloc[item_options.index(selected_item_str)]
            if st.button("🛒 Add to Cart", type="primary", use_container_width=True, key="btn_quick_add"):
                item_id = selected_row['id']
                name = selected_row['name']
                price = selected_row['price']
                stock = selected_row['stock']
                cat = selected_row['category']
                
                if cat != "Services" and stock == 0:
                    st.error(f"Item '{name}' is out of stock!")
                else:
                    found = False
                    for c_item in st.session_state.cart:
                        if c_item['id'] == item_id:
                            if cat != "Services" and stock != -1 and c_item['qty'] >= stock:
                                st.warning(f"Stock limit reached for '{name}'.")
                            else:
                                c_item['qty'] += 1
                            found = True
                            break
                    if not found:
                        st.session_state.cart.append({
                            'id': item_id, 'name': name, 'price': price, 'qty': 1, 'category': cat,
                            'discount_type': 'none', 'discount_value': 0.0
                        })
                    st.success(f"Added to cart: {name} ({cat})")
                    st.rerun()

    st.divider()

    with st.form("barcode_form", clear_on_submit=True):
        b_col1, b_col2 = st.columns([4, 1])
        with b_col1:
            scanned_code = st.text_input("Barcode Scanner / Search", placeholder="Scan barcode or type item code...", key="scan_input")
        with b_col2:
            st.write("")
            submitted_scan = st.form_submit_button("Scan / Add")

        if submitted_scan and scanned_code:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            cursor.execute("SELECT id, name, price, stock, category FROM items WHERE barcode = %s", (scanned_code,))
            db_item = cursor.fetchone()
            
            if not db_item:
                cursor.execute("SELECT id, name, price, stock, category FROM items WHERE name ILIKE %s", (scanned_code,))
                db_item = cursor.fetchone()
                
            if not db_item:
                cursor.execute("SELECT id, name, price, stock, category FROM items WHERE name ILIKE %s", (f"%{scanned_code}%",))
                db_item = cursor.fetchone()
                
            conn.close()

            if db_item:
                item_id, name, price, stock, cat = db_item
                if cat != "Services" and stock == 0:
                    st.error(f"Item '{name}' is out of stock!")
                else:
                    found = False
                    for c_item in st.session_state.cart:
                        if c_item['id'] == item_id:
                            if cat != "Services" and stock != -1 and c_item['qty'] >= stock:
                                st.warning(f"Stock limit reached for '{name}'.")
                            else:
                                c_item['qty'] += 1
                            found = True
                            break
                    if not found:
                        st.session_state.cart.append({
                            'id': item_id, 'name': name, 'price': price, 'qty': 1, 'category': cat,
                            'discount_type': 'none', 'discount_value': 0.0
                        })
                    st.success(f"Added: {name} under {cat}")
                    st.rerun()
            else:
                st.error(f"Item not found: {scanned_code}")

    tab_serv, tab_inv, tab_sales = st.tabs(["🖨️ Services", "📦 Inventory", "📊 Daily Sales"])

    with tab_serv:
        st.subheader("Available Services")
        df_services = load_services()

        if df_services.empty:
            st.info("No services available.")
        else:
            for _, row in df_services.iterrows():
                c1, c2, c3 = st.columns([3, 1, 1])
                with c1:
                    st.write(f"**{row['name']}**")
                with c2:
                    st.write(f"₱{row['price']:,.2f}")
                with c3:
                    if st.button("➕ Add", key=f"srv_btn_{row['id']}"):
                        found = False
                        for c_item in st.session_state.cart:
                            if c_item['id'] == row['id']:
                                c_item['qty'] += 1
                                found = True
                                break
                        if not found:
                            st.session_state.cart.append({
                                'id': row['id'], 'name': row['name'], 'price': row['price'], 'qty': 1, 'category': 'Services',
                                'discount_type': 'none', 'discount_value': 0.0
                            })
                        st.rerun()

    with tab_inv:
        st.subheader("Available Inventory")
        df_inventory = load_inventory()

        if df_inventory.empty:
            st.info("No inventory items available.")
        else:
            st.dataframe(df_inventory, use_container_width=True, hide_index=True)
            
            st.divider()
            
            selected_cat_filter = st.selectbox("I-filter ang Inventory ayon sa Category", options=["Lahat ng Category"] + INVENTORY_CATEGORIES)
            
            if selected_cat_filter != "Lahat ng Category":
                filtered_df = df_inventory[df_inventory["category"] == selected_cat_filter]
            else:
                filtered_df = df_inventory

            for _, row in filtered_df.iterrows():
                c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
                with c1:
                    st.write(f"**{row['name']}** \n`{row['category']}`")
                with c2:
                    st.write(f"Stock: {row['stock'] if row['stock'] != -1 else 'Unli'}")
                with c3:
                    st.write(f"₱{row['price']:,.2f}")
                with c4:
                    if st.button("➕ Add", key=f"inv_btn_{row['id']}"):
                        if row['stock'] == 0:
                            st.error("Out of stock!")
                        else:
                            found = False
                            for c_item in st.session_state.cart:
                                if c_item['id'] == row['id']:
                                    if row['stock'] != -1 and c_item['qty'] >= row['stock']:
                                        st.warning("Stock limit reached.")
                                    else:
                                        c_item['qty'] += 1
                                    found = True
                                    break
                            if not found:
                                st.session_state.cart.append({
                                    'id': row['id'], 'name': row['name'], 'price': row['price'], 'qty': 1, 'category': row['category'],
                                    'discount_type': 'none', 'discount_value': 0.0
                                })
                            st.rerun()

    with tab_sales:
        st.subheader("Daily Sales Input & Export")
        
        with st.expander("➕ Input New Daily Sale Record Manually (With Item & Stock Deduction)"):
            with st.form("manual_sale_form", clear_on_submit=True):
                m_date = st.date_input("Sale Date", value=datetime.today())
                m_time = st.time_input("Sale Time", value=datetime.now().time())
                m_si = st.text_input("SI Number")
                m_customer = st.text_input("Customer Name")
                
                df_all_items_manual = load_all_items()
                item_choices = []
                item_map = {}
                if not df_all_items_manual.empty:
                    for _, r in df_all_items_manual.iterrows():
                        label = f"[{r['category']}] {r['name']} (₱{r['price']:,.2f})"
                        item_choices.append(label)
                        item_map[label] = r
                
                selected_manual_item = st.selectbox("Select Item / Service", options=["-- Piliin ang Item --"] + item_choices)
                m_qty = st.number_input("Quantity", min_value=1, step=1, value=1)
                
                submitted_manual = st.form_submit_button("💾 Save Sale & Deduct Stock")
                if submitted_manual:
                    if not m_si:
                        st.error("Please provide an SI Number.")
                    elif selected_manual_item == "-- Piliin ang Item --":
                        st.error("Please select an item.")
                    else:
                        r_item = item_map[selected_manual_item]
                        item_id = r_item['id']
                        item_name = r_item['name']
                        item_price = r_item['price']
                        item_cat = r_item['category']
                        item_stock = r_item['stock']
                        
                        if item_cat != "Services" and item_stock != -1 and m_qty > item_stock:
                            st.error(f"Insufficient stock! Available stock: {item_stock}")
                        else:
                            total_amount = item_price * m_qty
                            full_datetime = f"{m_date} {m_time.strftime('%H:%M:%S')}"
                            
                            conn = get_db_connection()
                            cursor = conn.cursor()
                            
                            cursor.execute('''
                                INSERT INTO sales (date_time, si_number, customer_name, total)
                                VALUES (%s, %s, %s, %s)
                                RETURNING id
                            ''', (full_datetime, m_si, m_customer if m_customer else "Walk-in", float(total_amount)))
                            sale_id = cursor.fetchone()[0]
                            
                            cursor.execute('''
                                INSERT INTO sales_details (sale_id, item_name, price, quantity, subtotal)
                                VALUES (%s, %s, %s, %s, %s)
                            ''', (sale_id, str(item_name), float(item_price), int(m_qty), float(total_amount)))
                            
                            if item_cat != 'Services':
                                cursor.execute('''
                                    UPDATE items SET stock = stock - %s WHERE id = %s AND stock != -1
                                ''', (int(m_qty), int(item_id)))
                                
                            conn.commit()
                            conn.close()
                            st.cache_data.clear()
                            st.success("Manual sale recorded and inventory stock updated successfully!")
                            st.rerun()

        st.divider()
        
        f_col1, f_col2 = st.columns([1, 2])
        with f_col1:
            enable_date_filter = st.checkbox("Filter by Date")
        
        selected_filter_date = None
        if enable_date_filter:
            with f_col2:
                selected_filter_date = st.date_input("Select Sales Date", value=datetime.today(), key="sales_date_filter")

        conn = get_db_connection()
        if enable_date_filter and selected_filter_date:
            date_str = selected_filter_date.strftime("%Y-%m-%d")
            query = """
                SELECT s.id, s.date_time, s.si_number, s.customer_name, 
                       STRING_AGG(sd.item_name, ', ') AS item_names, s.total 
                FROM sales s
                LEFT JOIN sales_details sd ON s.id = sd.sale_id
                WHERE s.date_time LIKE %s
                GROUP BY s.id, s.date_time, s.si_number, s.customer_name, s.total
                ORDER BY s.id DESC
            """
            df_sales_raw = pd.read_sql(query, conn, params=(f"{date_str}%",))
        else:
            query = """
                SELECT s.id, s.date_time, s.si_number, s.customer_name, 
                       STRING_AGG(sd.item_name, ', ') AS item_names, s.total 
                FROM sales s
                LEFT JOIN sales_details sd ON s.id = sd.sale_id
                GROUP BY s.id, s.date_time, s.si_number, s.customer_name, s.total
                ORDER BY s.id DESC
            """
            df_sales_raw = pd.read_sql(query, conn)
        conn.close()

        if df_sales_raw.empty:
            st.info("No sales records found.")
        else:
            df_display = df_sales_raw[['date_time', 'si_number', 'customer_name', 'item_names', 'total']].copy()
            df_display.columns = ['Date & Time', 'SI Number', 'Customer Name', 'Items Bought', 'Total (₱)']
            
            st.dataframe(df_display, use_container_width=True, hide_index=True)
            
            csv_data = df_display.to_csv(index=False).encode('utf-8')

            st.download_button(
                label="📥 Export Daily Sales to CSV (Excel Compatible)",
                data=csv_data,
                file_name=f"daily_sales_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv"
            )
            
            st.divider()
            st.subheader("Manage / Delete Sale Record")
            
            sale_options = {f"SI: {row['si_number']} | {row['customer_name']} | ₱{row['total']:,.2f} ({row['date_time']})": row['id'] for _, row in df_sales_raw.iterrows()}
            selected_sale_label = st.selectbox("Select Sale to Delete", options=["-- Piliin ang Sale --"] + list(sale_options.keys()))
            
            if selected_sale_label != "-- Piliin ang Sale --":
                target_sale_id = sale_options[selected_sale_label]
                if st.button("🗑️ Delete Selected Sale Record", type="secondary"):
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    cursor.execute("DELETE FROM sales_details WHERE sale_id=%s", (target_sale_id,))
                    cursor.execute("DELETE FROM sales WHERE id=%s", (target_sale_id,))
                    conn.commit()
                    conn.close()
                    st.cache_data.clear()
                    st.success("Sale record deleted successfully!")
                    st.rerun()

with right_col:
    st.markdown("### 🛒 Current Order")
    
    if st.button("Clear Cart"):
        st.session_state.cart = []
        st.rerun()

    if not st.session_state.cart:
        st.info("Cart is empty.")
    else:
        subtotal = 0.0
        tax_services = 0.0
        tax_inventory = 0.0

        customer_type = st.selectbox("Customer Type", ["Regular Customer", "Government Customer"])
        si_number_input = st.text_input("SI Number (Sales Invoice #)", placeholder="Enter SI Number...")
        customer_name_input = st.text_input("Customer Name", placeholder="Enter customer name...", value=customer_type)

        for idx, item in enumerate(st.session_state.cart):
            base_total = item['price'] * item['qty']
            disc_amt = 0.0
            if item['discount_type'] == 'percentage':
                disc_amt = base_total * (item['discount_value'] / 100.0)
            elif item['discount_type'] == 'fixed':
                disc_amt = item['discount_value'] * item['qty']
            
            if disc_amt > base_total:
                disc_amt = base_total
                
            item_subtotal = base_total - disc_amt
            item['subtotal'] = item_subtotal

            cols = st.columns([3, 1, 1, 1])
            with cols[0]:
                st.write(f"**{item['name']}** \n`{item['category']}` (₱{item['price']:,.2f} x {item['qty']})")
                if item['discount_type'] != 'none':
                    disc_symbol = '%' if item['discount_type'] == 'percentage' else '₱'
                    st.caption(f"Disc: {item['discount_value']}{disc_symbol} (-₱{disc_amt:,.2f})")
            with cols[1]:
                if st.button("➕", key=f"inc_{idx}"):
                    item['qty'] += 1
                    st.rerun()
            with cols[2]:
                if st.button("➖", key=f"dec_{idx}"):
                    item['qty'] -= 1
                    if item['qty'] <= 0:
                        st.session_state.cart.pop(idx)
                    st.rerun()
            with cols[3]:
                if st.button("🏷️", key=f"disc_{idx}"):
                    edit_discount_dialog(idx, item)

            subtotal += item_subtotal

            if customer_type == "Government Customer":
                if item['category'] == "Services":
                    tax_services += item_subtotal * (settings['tax_rate_services'] / 100.0)
                else:
                    tax_inventory += item_subtotal * (settings['tax_rate_inventory'] / 100.0)

        total_tax = tax_services + tax_inventory
        total_due = subtotal + total_tax

        st.divider()
        st.write(f"**Subtotal:** ₱ {subtotal:,.2f}")
        if customer_type == "Government Customer":
            st.write(f"**Services Tax ({settings['tax_rate_services']}%):** ₱ {tax_services:,.2f}")
            st.write(f"**Inventory Tax ({settings['tax_rate_inventory']}%):** ₱ {tax_inventory:,.2f}")
        st.markdown(f"### **TOTAL DUE:** ₱ {total_due:,.2f}")

        cash_tendered = st.number_input("Cash Tendered (₱)", min_value=0.0, step=10.0, value=0.0)
        change_amount = cash_tendered - total_due

        if cash_tendered > 0:
            if change_amount >= 0:
                st.success(f"Change: ₱ {change_amount:,.2f}")
            else:
                st.error(f"Insufficient Cash! Short by: ₱ {abs(change_amount):,.2f}")

        if st.button("✔ COMPLETE SALE / CHECKOUT", type="primary", use_container_width=True):
            if not si_number_input:
                st.error("Please enter an SI Number before checkout.")
            elif cash_tendered < total_due:
                st.error("Kulang ang ibinigay na cash ng customer.")
            else:
                date_time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO sales (date_time, si_number, customer_name, total)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id
                ''', (
                    date_time_str, 
                    si_number_input,
                    customer_name_input,
                    float(total_due)
                ))
                
                sale_id = cursor.fetchone()[0]

                for item in st.session_state.cart:
                    cursor.execute('''
                        INSERT INTO sales_details (sale_id, item_name, price, quantity, subtotal)
                        VALUES (%s, %s, %s, %s, %s)
                    ''', (
                        sale_id, 
                        str(item['name']), 
                        float(item['price']), 
                        int(item['qty']), 
                        float(item['subtotal'])
                    ))

                    if item['category'] != 'Services':
                        cursor.execute('''
                            UPDATE items SET stock = stock - %s WHERE id = %s AND stock != -1
                        ''', (int(item['qty']), int(item['id'])))

                conn.commit()
                conn.close()
                st.cache_data.clear()

                receipt_text = "=" * 42 + "\n"
                receipt_text += f"{settings['store_name']:^42}\n"
                receipt_text += f"TIN: {settings['tin_number']:^42}\n"
                receipt_text += "=" * 42 + "\n"
                receipt_text += f"SI Number: {si_number_input}\n"
                receipt_text += f"Date/Time: {date_time_str}\n"
                receipt_text += f"Customer: {customer_name_input}\n"
                receipt_text += "-" * 42 + "\n"
                for item in st.session_state.cart:
                    receipt_text += f"{item['name'][:15]:<16} {item['qty']:<3} ₱{item['subtotal']:<9.2f}\n"
                receipt_text += "-" * 42 + "\n"
                receipt_text += f"TOTAL DUE: ₱ {total_due:,.2f}\n"
                receipt_text += f"Cash Tendered: ₱ {cash_tendered:,.2f}\n"
                receipt_text += f"Change: ₱ {change_amount:,.2f}\n"
                receipt_text += "=" * 42 + "\n"
                receipt_text += f"{'SALAMAT SA PAGTANGKILIK!':^42}\n"

                st.session_state.cart = []
                st.success(f"Sale completed successfully! Saved to Supabase. Change: ₱ {change_amount:,.2f}")
                receipt_preview_dialog(receipt_text)
