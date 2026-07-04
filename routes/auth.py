import datetime
from flask import Blueprint, request, jsonify
from db import execute_query
from werkzeug.security import generate_password_hash, check_password_hash

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    email = data.get('email')
    password = data.get('password')
    
    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400
        
    # Query database
    user = execute_query("SELECT * FROM users WHERE email = %s AND password = %s", (email, password), fetch='one')
    
    if user:
        # Successful login
        return jsonify({
            "message": "Login successful",
            "user": {
                "id": user['id'],
                "email": user['email'],
                "role": "Admin"
            },
            "token": "demo-jwt-token-for-paperplane" # Simple token for frontend
        }), 200
        
    return jsonify({"error": "Invalid email or password"}), 401


# ==================================================
# CUSTOMER AUTHENTICATION & PORTAL ROUTES
# ==================================================

@auth_bp.route('/api/auth/customer/signup', methods=['POST'])
def customer_signup():
    data = request.get_json() or {}
    full_name = data.get('full_name', '').strip()
    personal_email = data.get('personal_email', '').strip()
    password = data.get('password', '').strip()
    confirm_password = data.get('confirm_password', '').strip()
    
    if not all([full_name, personal_email, password, confirm_password]):
        return jsonify({"error": "All fields are required"}), 400
        
    if password != confirm_password:
        return jsonify({"error": "Passwords do not match"}), 400
        
    try:
        # Check if email exists
        exists = execute_query("SELECT id FROM customers WHERE LOWER(personal_email) = LOWER(%s)", (personal_email,), fetch='one')
        if exists:
            return jsonify({"error": "An account with this email already exists"}), 400
            
        hashed_password = generate_password_hash(password)
        
        execute_query(
            "INSERT INTO customers (full_name, personal_email, password) VALUES (%s, %s, %s)",
            (full_name, personal_email, hashed_password),
            commit=True
        )
        return jsonify({"message": "Registration successful! Please log in."}), 201
    except Exception as e:
        print(f"Error during customer signup: {e}")
        return jsonify({"error": str(e)}), 500


@auth_bp.route('/api/auth/customer/login', methods=['POST'])
def customer_login():
    data = request.get_json() or {}
    personal_email = data.get('personal_email', '').strip()
    password = data.get('password', '').strip()
    
    if not personal_email or not password:
        return jsonify({"error": "Email and password are required"}), 400
        
    try:
        user = execute_query("SELECT * FROM customers WHERE LOWER(personal_email) = LOWER(%s)", (personal_email,), fetch='one')
        
        if not user or not check_password_hash(user['password'], password):
            return jsonify({"error": "Invalid email or password"}), 401
            
        return jsonify({
            "message": "Login successful",
            "user": {
                "id": user['id'],
                "full_name": user['full_name'],
                "personal_email": user['personal_email']
            },
            "token": f"customer-token-{user['id']}"
        }), 200
    except Exception as e:
        print(f"Error during customer login: {e}")
        return jsonify({"error": str(e)}), 500


@auth_bp.route('/api/customer/profile/<int:id>', methods=['GET'])
def get_customer_profile(id):
    try:
        user = execute_query("SELECT id, full_name, personal_email FROM customers WHERE id = %s", (id,), fetch='one')
        if not user:
            return jsonify({"error": "User profile not found"}), 404
        return jsonify(user)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@auth_bp.route('/api/customer/profile/<int:id>', methods=['PUT'])
def update_customer_profile(id):
    data = request.get_json() or {}
    full_name = data.get('full_name', '').strip()
    
    if not full_name:
        return jsonify({"error": "Full name is required"}), 400
        
    try:
        execute_query("UPDATE customers SET full_name = %s WHERE id = %s", (full_name, id), commit=True)
        return jsonify({"message": "Profile updated successfully"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@auth_bp.route('/api/customer/profile/<int:id>/change-password', methods=['PUT'])
def change_customer_password(id):
    data = request.get_json() or {}
    old_password = data.get('old_password', '').strip()
    new_password = data.get('new_password', '').strip()
    confirm_password = data.get('confirm_password', '').strip()
    
    if not all([old_password, new_password, confirm_password]):
        return jsonify({"error": "All password fields are required"}), 400
        
    if new_password != confirm_password:
        return jsonify({"error": "Confirm password does not match new password"}), 400
        
    try:
        user = execute_query("SELECT * FROM customers WHERE id = %s", (id,), fetch='one')
        if not user or not check_password_hash(user['password'], old_password):
            return jsonify({"error": "Incorrect current password"}), 401
            
        hashed_password = generate_password_hash(new_password)
        execute_query("UPDATE customers SET password = %s WHERE id = %s", (hashed_password, id), commit=True)
        return jsonify({"message": "Password changed successfully"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@auth_bp.route('/api/customer/enquiries', methods=['POST'])
def get_customer_enquiries():
    data = request.get_json() or {}
    company_name = data.get('company_name', '').strip()
    email = data.get('email', '').strip()
    
    if not company_name or not email:
        return jsonify({"error": "Company / Organization Name and Email are required"}), 400
        
    try:
        # Match case-insensitively using SQLite/MySQL LOWER function
        enquiries = execute_query(
            "SELECT * FROM enquiries WHERE LOWER(company_name) = LOWER(%s) AND LOWER(email) = LOWER(%s) ORDER BY created_at DESC",
            (company_name, email),
            fetch='all'
        )
        return jsonify(enquiries)
    except Exception as e:
        print(f"Error fetching customer enquiries: {e}")
        return jsonify({"error": str(e)}), 500


@auth_bp.route('/api/customer/quotations', methods=['POST'])
def get_customer_quotations():
    data = request.get_json() or {}
    company_name = data.get('company_name', '').strip()
    email = data.get('email', '').strip()
    
    if not company_name or not email:
        return jsonify({"error": "Company / Organization Name and Email are required"}), 400
        
    try:
        quotations = execute_query(
            """SELECT q.*, e.enquiry_code, e.status as enquiry_status, e.quotation_status, e.company_name, e.gift_category, e.quantity 
               FROM quotations q 
               JOIN enquiries e ON q.enquiry_id = e.id 
               WHERE LOWER(e.company_name) = LOWER(%s) AND LOWER(e.email) = LOWER(%s) 
               ORDER BY q.created_at DESC""",
            (company_name, email),
            fetch='all'
        )
        return jsonify(quotations)
    except Exception as e:
        print(f"Error fetching customer quotations: {e}")
        return jsonify({"error": str(e)}), 500
