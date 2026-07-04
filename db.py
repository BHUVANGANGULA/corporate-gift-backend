import os
import sqlite3
import mysql.connector
from flask import g, has_app_context
from config import Config

# Global variable to check which database is active
DB_MODE = "MYSQL" # Can be "MYSQL" or "SQLITE"
DB_MODE_DETECTED = False
SQLITE_DB_PATH = os.path.join(os.path.dirname(__file__), "gifting_portal.db")

def detect_db_mode():
    global DB_MODE, DB_MODE_DETECTED
    if DB_MODE_DETECTED:
        return
        
    try:
        # Check if MySQL config is set to defaults
        if Config.DB_HOST and Config.DB_PASSWORD != "YOUR_MYSQL_PASSWORD" and Config.DB_PASSWORD.strip() != "":
            # Set a fast 2-second timeout to check if MySQL is running
            conn = mysql.connector.connect(
                host=Config.DB_HOST,
                user=Config.DB_USER,
                password=Config.DB_PASSWORD,
                connection_timeout=2,
                auth_plugin='mysql_native_password'
            )
            cursor = conn.cursor()
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {Config.DB_NAME}")
            cursor.close()
            conn.close()
            DB_MODE = "MYSQL"
            print("MySQL connection successful. Database mode: MYSQL")
        else:
            DB_MODE = "SQLITE"
            print("MySQL credentials are placeholders. Using SQLite fallback mode.")
    except Exception as e:
        print(f"MySQL Connection failed, falling back to SQLite. Error: {e}")
        DB_MODE = "SQLITE"
        
    DB_MODE_DETECTED = True

def _create_connection():
    global DB_MODE
    if DB_MODE == "MYSQL":
        try:
            return mysql.connector.connect(
                host=Config.DB_HOST,
                user=Config.DB_USER,
                password=Config.DB_PASSWORD,
                database=Config.DB_NAME,
                connection_timeout=2,
                auth_plugin='mysql_native_password'
            )
        except Exception as e:
            print(f"MySQL reconnect failed, using SQLite instead: {e}")
            DB_MODE = "SQLITE"
    
    conn = sqlite3.connect(SQLITE_DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def get_connection():
    global DB_MODE
    detect_db_mode()
    
    if has_app_context():
        if 'db_conn' not in g:
            g.db_conn = _create_connection()
        return g.db_conn
    return _create_connection()

def close_db_connection():
    if has_app_context():
        conn = g.pop('db_conn', None)
        if conn is not None:
            try:
                conn.close()
            except Exception as e:
                print(f"Error closing cached connection: {e}")

def execute_query(query, params=None, fetch='all', commit=False):
    """
    Executes a query using %s placeholders. If SQLite is active, 
    automatically translates %s to ? placeholders.
    Returns results as a list of dicts for SELECT queries, 
    or the last inserted ID / row count for INSERT/UPDATE/DELETE.
    """
    in_flask = has_app_context()
    conn = get_connection()
    is_sqlite = (DB_MODE == "SQLITE")
    
    # Translate query if SQLite
    if is_sqlite:
        query = query.replace("%s", "?")
        
    try:
        if is_sqlite:
            # SQLite returns row tuple, let's configure row factory to get dicts
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
        else:
            # MySQL cursor dictionary mode
            cursor = conn.cursor(dictionary=True)
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
                
        if commit:
            conn.commit()
            last_id = cursor.lastrowid
            row_count = cursor.rowcount
            cursor.close()
            if not in_flask:
                conn.close()
            return {"lastrowid": last_id, "rowcount": row_count}
            
        if fetch == 'all':
            rows = cursor.fetchall()
            # If SQLite, convert row objects to dicts
            if is_sqlite and rows:
                results = [dict(row) for row in rows]
            else:
                results = [dict(row) for row in rows] if rows else []
        elif fetch == 'one':
            row = cursor.fetchone()
            if is_sqlite and row:
                results = dict(row)
            else:
                results = dict(row) if row else None
        else:
            results = None
            
        cursor.close()
        if not in_flask:
            conn.close()
        return results
    except Exception as e:
        print(f"Database Query Error: {e}\nQuery: {query}\nParams: {params}")
        if not in_flask:
            conn.close()
        raise e

def init_db():
    """
    Initializes the database schema for the active database mode.
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    # We will create tables. If SQLite, use SQLite compatible syntax.
    is_sqlite = (DB_MODE == "SQLITE")
    
    try:
        if is_sqlite:
            # SQLite DDL
            cursor.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                personal_email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS support_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                customer_email TEXT NOT NULL,
                subject TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS enquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                enquiry_code TEXT NOT NULL UNIQUE,
                company_name TEXT NOT NULL,
                contact_person TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT NOT NULL,
                gift_category TEXT NOT NULL,
                occasion TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                budget_per_gift REAL NOT NULL,
                branding_required TEXT NOT NULL,
                logo_file TEXT NULL,
                delivery_date TEXT NOT NULL,
                delivery_location TEXT NOT NULL,
                message TEXT NULL,
                status TEXT DEFAULT 'Pending',
                priority TEXT DEFAULT 'Medium',
                quotation_status TEXT DEFAULT 'Pending',
                customer_response_note TEXT NULL,
                customer_response_date TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                ideal_for TEXT NOT NULL,
                starting_budget REAL NOT NULL,
                branding_available TEXT DEFAULT 'Yes'
            );

            CREATE TABLE IF NOT EXISTS quotations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                enquiry_id INTEGER NOT NULL,
                price_per_gift REAL NOT NULL,
                packaging_cost REAL NOT NULL,
                branding_cost REAL NOT NULL,
                delivery_cost REAL NOT NULL,
                discount REAL DEFAULT 0.00,
                tax_percentage REAL DEFAULT 0.00,
                subtotal REAL NOT NULL,
                discount_amount REAL NOT NULL,
                tax_amount REAL NOT NULL,
                final_amount REAL NOT NULL,
                notes TEXT NULL,
                valid_until TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (enquiry_id) REFERENCES enquiries(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS status_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                enquiry_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                notes TEXT NULL,
                updated_by TEXT DEFAULT 'System',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (enquiry_id) REFERENCES enquiries(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                enquiry_id INTEGER NULL,
                recipient TEXT NOT NULL,
                subject TEXT NOT NULL,
                body TEXT NOT NULL,
                type TEXT DEFAULT 'Email',
                status TEXT DEFAULT 'Sent',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (enquiry_id) REFERENCES enquiries(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS ai_suggestions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                enquiry_id INTEGER NOT NULL UNIQUE,
                recommended_package TEXT NOT NULL,
                reason TEXT NOT NULL,
                suggested_items TEXT NOT NULL,
                branding_suggestion TEXT NOT NULL,
                estimated_price_range TEXT NOT NULL,
                priority_level TEXT NOT NULL,
                followup_message TEXT NOT NULL,
                quotation_summary TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (enquiry_id) REFERENCES enquiries(id) ON DELETE CASCADE
            );
            """)
            conn.commit()
            
            # Create indices for SQLite performance optimization
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_enquiries_status ON enquiries(status);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_enquiries_created_at ON enquiries(created_at);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_enquiries_code ON enquiries(enquiry_code);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_enquiries_email ON enquiries(email);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_quotations_enquiry_id ON quotations(enquiry_id);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_status_history_enquiry_id ON status_history(enquiry_id);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_notifications_enquiry_id ON notifications(enquiry_id);")
            conn.commit()
            
            # Check if admin user exists, insert if not
            cursor.execute("SELECT COUNT(*) as count FROM users")
            if cursor.fetchone()[0] == 0:
                cursor.execute("INSERT INTO users (email, password) VALUES (?, ?)", ('admin@paperplane.com', 'admin123'))
                conn.commit()
                
            # Check if default products exist, insert if not
            cursor.execute("SELECT COUNT(*) as count FROM products")
            if cursor.fetchone()[0] == 0:
                products = [
                    ('Employee Welcome Kits', 'Comprehensive onboarding pack containing a notebook, premium pen, ceramic mug, and a tech gadget.', 'New hires onboarding and welcome events', 1200.00, 'Yes'),
                    ('Festival Hampers', 'Rich assortment of premium dry fruits, gourmet chocolates, scented candles, and traditional sweets.', 'Diwali, New Year, and seasonal festivals', 1500.00, 'Yes'),
                    ('Executive Gift Boxes', 'Sophisticated set with a genuine leather planner, metal cardholder, wireless charger, and premium coffee blend.', 'Board members, VIP clients, and top executives', 2500.00, 'Yes'),
                    ('Event Giveaway Kits', 'Eco-friendly kit with a cotton tote bag, bamboo flask, seed paper notepad, and a metal badge.', 'Conferences, webinars, and annual meets', 600.00, 'Yes'),
                    ('Branded Merchandise', 'High-quality apparel including polo t-shirts, hoodies, and metal water bottles with company logo.', 'Company pride and general employee gifting', 800.00, 'Yes'),
                    ('Custom Corporate Hampers', 'Fully customizable hampers with multiple snacks, beverages, tech accessories, and branded goodies.', 'Custom corporate milestones and anniversaries', 1800.00, 'Yes'),
                    ('Greeting Cards', 'Premium textured greeting cards with custom foil printing and personalized envelope.', 'Personal messages, holiday greetings, and thank-yous', 150.00, 'No'),
                    ('Personalized Gift Boxes', 'Specially curated boxes containing laser-engraved items tailored to individual preferences.', 'Client appreciation and employee milestones', 2000.00, 'Yes')
                ]
                cursor.executemany("INSERT INTO products (name, description, ideal_for, starting_budget, branding_available) VALUES (?, ?, ?, ?, ?)", products)
                conn.commit()
        else:
            # MySQL DDL - executes tables structure
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                email VARCHAR(255) NOT NULL UNIQUE,
                password VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                id INT AUTO_INCREMENT PRIMARY KEY,
                full_name VARCHAR(255) NOT NULL,
                personal_email VARCHAR(255) NOT NULL UNIQUE,
                password VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS support_requests (
                id INT AUTO_INCREMENT PRIMARY KEY,
                customer_name VARCHAR(255) NOT NULL,
                customer_email VARCHAR(255) NOT NULL,
                subject VARCHAR(255) NOT NULL,
                message TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS enquiries (
                id INT AUTO_INCREMENT PRIMARY KEY,
                enquiry_code VARCHAR(50) NOT NULL UNIQUE,
                company_name VARCHAR(255) NOT NULL,
                contact_person VARCHAR(255) NOT NULL,
                email VARCHAR(255) NOT NULL,
                phone VARCHAR(50) NOT NULL,
                gift_category VARCHAR(100) NOT NULL,
                occasion VARCHAR(100) NOT NULL,
                quantity INT NOT NULL,
                budget_per_gift DECIMAL(10, 2) NOT NULL,
                branding_required VARCHAR(10) NOT NULL,
                logo_file VARCHAR(255) NULL,
                delivery_date DATE NOT NULL,
                delivery_location VARCHAR(255) NOT NULL,
                message TEXT NULL,
                status VARCHAR(50) DEFAULT 'Pending',
                priority VARCHAR(50) DEFAULT 'Medium',
                quotation_status VARCHAR(50) DEFAULT 'Pending',
                customer_response_note TEXT NULL,
                customer_response_date TIMESTAMP NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            );
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                description TEXT NOT NULL,
                ideal_for VARCHAR(255) NOT NULL,
                starting_budget DECIMAL(10, 2) NOT NULL,
                branding_available VARCHAR(10) DEFAULT 'Yes'
            );
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS quotations (
                id INT AUTO_INCREMENT PRIMARY KEY,
                enquiry_id INT NOT NULL,
                price_per_gift DECIMAL(10, 2) NOT NULL,
                packaging_cost DECIMAL(10, 2) NOT NULL,
                branding_cost DECIMAL(10, 2) NOT NULL,
                delivery_cost DECIMAL(10, 2) NOT NULL,
                discount DECIMAL(10, 2) DEFAULT 0.00,
                tax_percentage DECIMAL(5, 2) DEFAULT 0.00,
                subtotal DECIMAL(10, 2) NOT NULL,
                discount_amount DECIMAL(10, 2) NOT NULL,
                tax_amount DECIMAL(10, 2) NOT NULL,
                final_amount DECIMAL(10, 2) NOT NULL,
                notes TEXT NULL,
                valid_until DATE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (enquiry_id) REFERENCES enquiries(id) ON DELETE CASCADE
            );
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS status_history (
                id INT AUTO_INCREMENT PRIMARY KEY,
                enquiry_id INT NOT NULL,
                status VARCHAR(50) NOT NULL,
                notes TEXT NULL,
                updated_by VARCHAR(255) DEFAULT 'System',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (enquiry_id) REFERENCES enquiries(id) ON DELETE CASCADE
            );
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INT AUTO_INCREMENT PRIMARY KEY,
                enquiry_id INT NULL,
                recipient VARCHAR(255) NOT NULL,
                subject VARCHAR(255) NOT NULL,
                body TEXT NOT NULL,
                type VARCHAR(50) DEFAULT 'Email',
                status VARCHAR(50) DEFAULT 'Sent',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (enquiry_id) REFERENCES enquiries(id) ON DELETE SET NULL
            );
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS ai_suggestions (
                id INT AUTO_INCREMENT PRIMARY KEY,
                enquiry_id INT NOT NULL UNIQUE,
                recommended_package VARCHAR(255) NOT NULL,
                reason TEXT NOT NULL,
                suggested_items TEXT NOT NULL,
                branding_suggestion TEXT NOT NULL,
                estimated_price_range VARCHAR(100) NOT NULL,
                priority_level VARCHAR(50) NOT NULL,
                followup_message TEXT NOT NULL,
                quotation_summary TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (enquiry_id) REFERENCES enquiries(id) ON DELETE CASCADE
            );
            """)
            conn.commit()
            
            # Create indices for MySQL performance optimization (wrapped in try/except)
            for idx_stmt in [
                "CREATE INDEX idx_enquiries_status ON enquiries(status);",
                "CREATE INDEX idx_enquiries_created_at ON enquiries(created_at);",
                "CREATE INDEX idx_enquiries_code ON enquiries(enquiry_code);",
                "CREATE INDEX idx_enquiries_email ON enquiries(email);",
                "CREATE INDEX idx_quotations_enquiry_id ON quotations(enquiry_id);",
                "CREATE INDEX idx_status_history_enquiry_id ON status_history(enquiry_id);",
                "CREATE INDEX idx_notifications_enquiry_id ON notifications(enquiry_id);"
            ]:
                try:
                    cursor.execute(idx_stmt)
                except Exception:
                    pass # Index already exists or not supported
            conn.commit()
            
            # Check if admin user exists, insert if not
            cursor.execute("SELECT COUNT(*) as count FROM users")
            if cursor.fetchone()[0] == 0:
                cursor.execute("INSERT INTO users (email, password) VALUES (%s, %s)", ('admin@paperplane.com', 'admin123'))
                conn.commit()
                
            # Check if default products exist, insert if not
            cursor.execute("SELECT COUNT(*) as count FROM products")
            if cursor.fetchone()[0] == 0:
                products = [
                    ('Employee Welcome Kits', 'Comprehensive onboarding pack containing a notebook, premium pen, ceramic mug, and a tech gadget.', 'New hires onboarding and welcome events', 1200.00, 'Yes'),
                    ('Festival Hampers', 'Rich assortment of premium dry fruits, gourmet chocolates, scented candles, and traditional sweets.', 'Diwali, New Year, and seasonal festivals', 1500.00, 'Yes'),
                    ('Executive Gift Boxes', 'Sophisticated set with a genuine leather planner, metal cardholder, wireless charger, and premium coffee blend.', 'Board members, VIP clients, and top executives', 2500.00, 'Yes'),
                    ('Event Giveaway Kits', 'Eco-friendly kit with a cotton tote bag, bamboo flask, seed paper notepad, and a metal badge.', 'Conferences, webinars, and annual meets', 600.00, 'Yes'),
                    ('Branded Merchandise', 'High-quality apparel including polo t-shirts, hoodies, and metal water bottles with company logo.', 'Company pride and general employee gifting', 800.00, 'Yes'),
                    ('Custom Corporate Hampers', 'Fully customizable hampers with multiple snacks, beverages, tech accessories, and branded goodies.', 'Custom corporate milestones and anniversaries', 1800.00, 'Yes'),
                    ('Greeting Cards', 'Premium textured greeting cards with custom foil printing and personalized envelope.', 'Personal messages, holiday greetings, and thank-yous', 150.00, 'No'),
                    ('Personalized Gift Boxes', 'Specially curated boxes containing laser-engraved items tailored to individual preferences.', 'Client appreciation and employee milestones', 2000.00, 'Yes')
                ]
                cursor.executemany("INSERT INTO products (name, description, ideal_for, starting_budget, branding_available) VALUES (%s, %s, %s, %s, %s)", products)
                conn.commit()

        # Safe migration: Add new columns if they do not exist in enquiries table
        # We try alteration queries one by one
        alter_queries = []
        if is_sqlite:
            alter_queries = [
                "ALTER TABLE enquiries ADD COLUMN quotation_status TEXT DEFAULT 'Pending'",
                "ALTER TABLE enquiries ADD COLUMN customer_response_note TEXT NULL",
                "ALTER TABLE enquiries ADD COLUMN customer_response_date TEXT NULL"
            ]
        else:
            alter_queries = [
                "ALTER TABLE enquiries ADD COLUMN quotation_status VARCHAR(50) DEFAULT 'Pending'",
                "ALTER TABLE enquiries ADD COLUMN customer_response_note TEXT NULL",
                "ALTER TABLE enquiries ADD COLUMN customer_response_date TIMESTAMP NULL"
            ]
        
        for q in alter_queries:
            try:
                cursor.execute(q)
                conn.commit()
            except Exception:
                # Expect column already exists error
                pass
                
        print(f"Database initialized successfully in {DB_MODE} mode.")
    except Exception as e:
        print(f"Error during database initialization: {e}")
        raise e
    finally:
        cursor.close()
        conn.close()
