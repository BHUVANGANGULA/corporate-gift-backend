import os
import random
import datetime
from flask import Blueprint, request, jsonify
from werkzeug.utils import secure_filename
from db import execute_query
from config import Config
from routes.email_service import (
    send_email, format_admin_notification, format_customer_confirmation,
    format_customer_approved_email, format_sales_approved_email,
    format_sales_changes_requested_email, format_sales_rejected_email,
    format_customer_rejected_email
)

enquiries_bp = Blueprint('enquiries', __name__)

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def generate_enquiry_code():
    year = datetime.datetime.now().year
    # Format PQ-2026-XXXX where XXXX is random digits
    while True:
        code = f"PQ-{year}-{random.randint(1000, 9999)}"
        # Check uniqueness
        exists = execute_query("SELECT id FROM enquiries WHERE enquiry_code = %s", (code,), fetch='one')
        if not exists:
            return code

@enquiries_bp.route('/api/enquiries', methods=['POST'])
def create_enquiry():
    # Enquiries fields: company_name, contact_person, email, phone, gift_category, occasion, quantity, budget_per_gift, branding_required, logo_file, delivery_date, delivery_location, message
    try:
        # Check if form data is sent (since logo upload uses multipart/form-data)
        if request.content_type and 'multipart/form-data' in request.content_type:
            form = request.form
            logo = request.files.get('logo_file')
        else:
            form = request.get_json() or {}
            logo = None
            
        company_name = form.get('company_name')
        contact_person = form.get('contact_person')
        email = form.get('email')
        phone = form.get('phone')
        gift_category = form.get('gift_category')
        occasion = form.get('occasion')
        quantity = form.get('quantity')
        budget_per_gift = form.get('budget_per_gift')
        branding_required = form.get('branding_required', 'No')
        delivery_date = form.get('delivery_date')
        delivery_location = form.get('delivery_location')
        message = form.get('message')
        
        # Validations
        if not all([company_name, contact_person, email, phone, gift_category, occasion, quantity, budget_per_gift, delivery_date, delivery_location]):
            return jsonify({"error": "Missing required fields"}), 400
            
        try:
            qty = int(quantity)
            if qty <= 0:
                return jsonify({"error": "Quantity must be greater than 0"}), 400
        except ValueError:
            return jsonify({"error": "Quantity must be a valid integer"}), 400
            
        try:
            budget = float(budget_per_gift)
            if budget <= 0:
                return jsonify({"error": "Budget per gift must be greater than 0"}), 400
        except ValueError:
            return jsonify({"error": "Budget per gift must be a valid decimal number"}), 400
            
        # Logo upload handling
        logo_filename = None
        if logo and logo.filename:
            filename = secure_filename(logo.filename)
            unique_filename = f"{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}"
            logo.save(os.path.join(UPLOAD_FOLDER, unique_filename))
            logo_filename = unique_filename
            
        enquiry_code = generate_enquiry_code()
        
        # Determine priority level based on rules
        priority = "Medium"
        if qty >= 500 or (qty * budget) >= 200000:
            priority = "High"
        elif qty < 50:
            priority = "Low"
            
        # Insert to DB
        result = execute_query(
            """INSERT INTO enquiries 
               (enquiry_code, company_name, contact_person, email, phone, gift_category, occasion, quantity, budget_per_gift, branding_required, logo_file, delivery_date, delivery_location, message, status, priority) 
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Pending', %s)""",
            (enquiry_code, company_name, contact_person, email, phone, gift_category, occasion, qty, budget, branding_required, logo_filename, delivery_date, delivery_location, message, priority),
            commit=True
        )
        
        enquiry_id = result['lastrowid']
        
        # Prepare enquiry object for emails
        new_enquiry = {
            "enquiry_code": enquiry_code,
            "company_name": company_name,
            "contact_person": contact_person,
            "email": email,
            "phone": phone,
            "gift_category": gift_category,
            "occasion": occasion,
            "quantity": qty,
            "budget_per_gift": budget,
            "branding_required": branding_required,
            "delivery_date": delivery_date,
            "delivery_location": delivery_location,
            "message": message
        }
        
        # Save initial status history record
        execute_query(
            "INSERT INTO status_history (enquiry_id, status, notes) VALUES (%s, %s, %s)",
            (enquiry_id, 'Pending', 'Enquiry submitted online by client.'),
            commit=True
        )
        
        # Send confirmation email to Customer
        customer_subject = "Your Corporate Gift Enquiry Has Been Received"
        customer_body = format_customer_confirmation(new_enquiry)
        cust_email_res = send_email(email, customer_subject, customer_body, enquiry_id)
        
        # Send alert email to Admin
        admin_subject = "New Corporate Gift Enquiry Received"
        admin_body = format_admin_notification(new_enquiry)
        admin_email_res = send_email(Config.ADMIN_EMAIL, admin_subject, admin_body, enquiry_id)
        
        return jsonify({
            "message": "Enquiry submitted successfully",
            "enquiry_id": enquiry_id,
            "enquiry_code": enquiry_code,
            "customer_email_status": cust_email_res["status"],
            "admin_email_status": admin_email_res["status"],
            "preview_data": {
                "customer": cust_email_res if cust_email_res["status"] == "Preview Mode" else None,
                "admin": admin_email_res if admin_email_res["status"] == "Preview Mode" else None
            }
        }), 201
        
    except Exception as e:
        print(f"Error creating enquiry: {e}")
        return jsonify({"error": str(e)}), 500

@enquiries_bp.route('/api/enquiries', methods=['GET'])
def get_enquiries():
    search = request.args.get('search', '').strip()
    status = request.args.get('status', '').strip()
    category = request.args.get('category', '').strip()
    sort_by = request.args.get('sort_by', 'created_at').strip()
    order = request.args.get('order', 'DESC').strip()
    
    # Base query
    query = "SELECT * FROM enquiries WHERE 1=1"
    params = []
    
    if search:
        query += " AND company_name LIKE %s"
        params.append(f"%{search}%")
    if status:
        query += " AND status = %s"
        params.append(status)
    if category:
        query += " AND gift_category = %s"
        params.append(category)
        
    # Validate sort parameter to prevent SQL injection
    valid_sorts = ['created_at', 'company_name', 'quantity', 'budget_per_gift', 'status', 'priority']
    if sort_by not in valid_sorts:
        sort_by = 'created_at'
        
    order = 'DESC' if order.upper() == 'DESC' else 'ASC'
    
    # Parse pagination parameters
    limit_str = request.args.get('limit', '').strip()
    page_str = request.args.get('page', '').strip()
    
    try:
        limit_val = int(limit_str) if limit_str else 100
        if limit_val <= 0:
            limit_val = 100
    except ValueError:
        limit_val = 100
        
    try:
        page_val = int(page_str) if page_str else 1
        if page_val <= 0:
            page_val = 1
    except ValueError:
        page_val = 1
        
    offset_val = (page_val - 1) * limit_val
    
    query += f" ORDER BY {sort_by} {order} LIMIT %s OFFSET %s"
    params.extend([limit_val, offset_val])
    
    try:
        enquiries = execute_query(query, tuple(params), fetch='all')
        return jsonify(enquiries)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@enquiries_bp.route('/api/enquiries/<int:id>', methods=['GET'])
def get_enquiry_by_id(id):
    try:
        enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (id,), fetch='one')
        if not enquiry:
            return jsonify({"error": "Enquiry not found"}), 404
            
        # Get AI suggestion
        ai_suggestion = execute_query("SELECT * FROM ai_suggestions WHERE enquiry_id = %s", (id,), fetch='one')
        
        # Get quotation
        quotation = execute_query("SELECT * FROM quotations WHERE enquiry_id = %s", (id,), fetch='one')
        
        # Get status history
        history = execute_query("SELECT * FROM status_history WHERE enquiry_id = %s ORDER BY created_at DESC", (id,), fetch='all')
        
        # Get notifications history
        notifications = execute_query("SELECT * FROM notifications WHERE enquiry_id = %s ORDER BY created_at DESC", (id,), fetch='all')
        
        return jsonify({
            "enquiry": enquiry,
            "ai_suggestion": ai_suggestion,
            "quotation": quotation,
            "status_history": history,
            "email_history": notifications
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@enquiries_bp.route('/api/enquiries/<int:id>', methods=['PUT'])
def update_enquiry(id):
    try:
        form = request.get_json() or {}
        company_name = form.get('company_name')
        contact_person = form.get('contact_person')
        email = form.get('email')
        phone = form.get('phone')
        gift_category = form.get('gift_category')
        occasion = form.get('occasion')
        quantity = form.get('quantity')
        budget_per_gift = form.get('budget_per_gift')
        branding_required = form.get('branding_required')
        delivery_date = form.get('delivery_date')
        delivery_location = form.get('delivery_location')
        message = form.get('message')
        priority = form.get('priority')
        
        # Simple update query execution
        execute_query(
            """UPDATE enquiries SET 
               company_name = %s, contact_person = %s, email = %s, phone = %s, 
               gift_category = %s, occasion = %s, quantity = %s, budget_per_gift = %s, 
               branding_required = %s, delivery_date = %s, delivery_location = %s, 
               message = %s, priority = %s
               WHERE id = %s""",
            (company_name, contact_person, email, phone, gift_category, occasion, 
             quantity, budget_per_gift, branding_required, delivery_date, delivery_location, 
             message, priority, id),
            commit=True
        )
        return jsonify({"message": "Enquiry updated successfully"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@enquiries_bp.route('/api/enquiries/<int:id>', methods=['DELETE'])
def delete_enquiry(id):
    try:
        execute_query("DELETE FROM enquiries WHERE id = %s", (id,), commit=True)
        return jsonify({"message": "Enquiry deleted successfully"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@enquiries_bp.route('/api/enquiries/<int:id>/status', methods=['PUT'])
def update_status(id):
    data = request.get_json() or {}
    status = data.get('status')
    notes = data.get('notes', '')
    send_notification = data.get('send_notification', False)
    
    if not status:
        return jsonify({"error": "Status is required"}), 400
        
    valid_statuses = ["Pending", "Under Review", "Package Suggested", "Quotation Sent", "Revision Requested", "Revised Quotation Sent", "Approved", "Production", "Dispatched", "Completed", "Rejected"]
    if status not in valid_statuses:
        return jsonify({"error": f"Invalid status. Must be one of: {', '.join(valid_statuses)}"}), 400
        
    try:
        # Get enquiry
        enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (id,), fetch='one')
        if not enquiry:
            return jsonify({"error": "Enquiry not found"}), 404
            
        # Update
        execute_query("UPDATE enquiries SET status = %s WHERE id = %s", (status, id), commit=True)
        
        # Log history
        execute_query(
            "INSERT INTO status_history (enquiry_id, status, notes, updated_by) VALUES (%s, %s, %s, %s)",
            (id, status, notes or f"Status updated to {status}", "Admin Portal"),
            commit=True
        )
        
        # Optional email
        email_res = None
        if send_notification:
            subject = f"Paper Plane Gifting - Enquiry Status Update: {status}"
            body = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <h2 style="color: #0a192f; border-bottom: 2px solid #f5a623; padding-bottom: 10px;">
                    Enquiry Status Update
                </h2>
                <p>Dear {enquiry['contact_person']},</p>
                <p>We would like to inform you that your bulk gifting enquiry for <strong>{enquiry['company_name']}</strong> (Code: <strong>{enquiry['enquiry_code']}</strong>) has been updated to <strong>{status}</strong>.</p>
                
                <div style="background-color: #f8f9fa; padding: 15px; border-left: 4px solid #f5a623; margin: 20px 0;">
                    <strong>Current Status:</strong> {status}<br/>
                    <strong>Notes / Updates:</strong> {notes or 'Our team has updated your enquiry status.'}<br/>
                    <strong>Last Updated:</strong> {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}
                </div>
                
                <p>You can track the ongoing progress using the tracking page on our web portal.</p>
                <p>Thank you for choosing Paper Plane!</p>
                <br/>
                <p>Best Regards,</p>
                <p><strong>Paper Plane Corporate Sales Team</strong></p>
            </body>
            </html>
            """
            email_res = send_email(enquiry['email'], subject, body, id)
            
        return jsonify({
            "message": "Status updated successfully",
            "email_status": email_res["status"] if email_res else "Not Sent",
            "preview": email_res if email_res and email_res["status"] == "Preview Mode" else None
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@enquiries_bp.route('/api/enquiries/track', methods=['POST'])
def track_enquiry():
    data = request.get_json() or {}
    enquiry_code = data.get('enquiry_code', '').strip()
    email = data.get('email', '').strip()
    
    if not enquiry_code or not email:
        return jsonify({"error": "Enquiry ID and Email are required"}), 400
        
    try:
        # Search by code and email (case insensitive email)
        enquiry = execute_query(
            "SELECT * FROM enquiries WHERE enquiry_code = %s AND LOWER(email) = LOWER(%s)",
            (enquiry_code, email),
            fetch='one'
        )
        
        if not enquiry:
            return jsonify({"error": "No matching enquiry found for the provided ID and Email"}), 404
            
        # Get quotation details if exists
        quotation = execute_query(
            "SELECT * FROM quotations WHERE enquiry_id = %s",
            (enquiry['id'],),
            fetch='one'
        )
        
        # Get history
        history = execute_query(
            "SELECT status, notes, created_at FROM status_history WHERE enquiry_id = %s ORDER BY created_at ASC",
            (enquiry['id'],),
            fetch='all'
        )
        
        return jsonify({
            "id": enquiry['id'],
            "enquiry_code": enquiry['enquiry_code'],
            "company_name": enquiry['company_name'],
            "gift_category": enquiry['gift_category'],
            "quantity": enquiry['quantity'],
            "budget_per_gift": enquiry['budget_per_gift'],
            "status": enquiry['status'],
            "quotation_status": enquiry.get('quotation_status', 'Pending'),
            "customer_response_note": enquiry.get('customer_response_note'),
            "customer_response_date": enquiry.get('customer_response_date'),
            "quotation_amount": quotation['final_amount'] if quotation else None,
            "quotation": quotation,
            "last_updated": enquiry['updated_at'],
            "timeline": history
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@enquiries_bp.route('/api/enquiries/<int:id>/approve', methods=['POST'])
def approve_quotation(id):
    try:
        enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (id,), fetch='one')
        if not enquiry:
            return jsonify({"error": "Enquiry not found"}), 404
            
        timestamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # Update db fields
        execute_query(
            """UPDATE enquiries SET 
               status = 'Approved', 
               quotation_status = 'Approved', 
               customer_response_note = 'Approved by customer', 
               customer_response_date = %s 
               WHERE id = %s""",
            (timestamp, id),
            commit=True
        )
        
        # Add timeline record
        execute_query(
            "INSERT INTO status_history (enquiry_id, status, notes, updated_by) VALUES (%s, %s, %s, %s)",
            (id, 'Approved', 'Quotation approved by customer.', 'Customer'),
            commit=True
        )
        
        # Retrieve updated enquiry for emails
        updated_enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (id,), fetch='one')
        
        # Notify Admin (sales team)
        sales_subject = f"Quotation Approved - {updated_enquiry['company_name']} ({updated_enquiry['enquiry_code']})"
        sales_body = format_sales_approved_email(updated_enquiry)
        sales_email_res = send_email(Config.ADMIN_EMAIL, sales_subject, sales_body, id)
        
        # Send confirmation email to customer
        customer_subject = f"Quotation Approval Confirmed - Paper Plane ({updated_enquiry['enquiry_code']})"
        customer_body = format_customer_approved_email(updated_enquiry)
        cust_email_res = send_email(updated_enquiry['email'], customer_subject, customer_body, id)
        
        return jsonify({
            "message": "Quotation approved successfully",
            "customer_email_status": cust_email_res["status"],
            "sales_email_status": sales_email_res["status"],
            "preview_data": {
                "customer": cust_email_res if cust_email_res["status"] == "Preview Mode" else None,
                "sales": sales_email_res if sales_email_res["status"] == "Preview Mode" else None
            }
        })
    except Exception as e:
        print(f"Error approving quotation: {e}")
        return jsonify({"error": str(e)}), 500

@enquiries_bp.route('/api/enquiries/<int:id>/request-changes', methods=['POST'])
def request_changes(id):
    try:
        data = request.get_json() or {}
        requested_changes = data.get('requested_changes', '').strip()
        
        if not requested_changes:
            return jsonify({"error": "Requested changes description is required"}), 400
            
        enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (id,), fetch='one')
        if not enquiry:
            return jsonify({"error": "Enquiry not found"}), 404
            
        timestamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # Update db fields
        execute_query(
            """UPDATE enquiries SET 
               status = 'Revision Requested', 
               quotation_status = 'Revision Requested', 
               customer_response_note = %s, 
               customer_response_date = %s 
               WHERE id = %s""",
            (requested_changes, timestamp, id),
            commit=True
        )
        
        # Add timeline record
        execute_query(
            "INSERT INTO status_history (enquiry_id, status, notes, updated_by) VALUES (%s, %s, %s, %s)",
            (id, 'Revision Requested', f"Revision requested: {requested_changes}", 'Customer'),
            commit=True
        )
        
        # Retrieve updated enquiry for emails
        updated_enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (id,), fetch='one')
        
        # Notify admin (sales team) via email
        sales_subject = f"Quotation Revision Requested - {updated_enquiry['company_name']} ({updated_enquiry['enquiry_code']})"
        sales_body = format_sales_changes_requested_email(updated_enquiry, requested_changes)
        sales_email_res = send_email(Config.ADMIN_EMAIL, sales_subject, sales_body, id)
        
        return jsonify({
            "message": "Revision request submitted successfully",
            "sales_email_status": sales_email_res["status"],
            "preview_data": {
                "sales": sales_email_res if sales_email_res["status"] == "Preview Mode" else None
            }
        })
    except Exception as e:
        print(f"Error requesting changes: {e}")
        return jsonify({"error": str(e)}), 500

@enquiries_bp.route('/api/enquiries/<int:id>/reject', methods=['POST'])
def reject_quotation(id):
    try:
        data = request.get_json() or {}
        reason = data.get('reason', '').strip()
        
        enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (id,), fetch='one')
        if not enquiry:
            return jsonify({"error": "Enquiry not found"}), 404
            
        timestamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # Update db fields
        execute_query(
            """UPDATE enquiries SET 
               status = 'Rejected', 
               quotation_status = 'Rejected', 
               customer_response_note = %s, 
               customer_response_date = %s 
               WHERE id = %s""",
            (reason or 'Quotation rejected by customer', timestamp, id),
            commit=True
        )
        
        # Add timeline record
        execute_query(
            "INSERT INTO status_history (enquiry_id, status, notes, updated_by) VALUES (%s, %s, %s, %s)",
            (id, 'Rejected', f"Quotation rejected by customer. Reason: {reason or 'Not specified'}", 'Customer'),
            commit=True
        )
        
        # Retrieve updated enquiry for emails
        updated_enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (id,), fetch='one')
        
        # Notify admin (sales team) via email
        sales_subject = f"Quotation Rejected - {updated_enquiry['company_name']} ({updated_enquiry['enquiry_code']})"
        sales_body = format_sales_rejected_email(updated_enquiry, reason)
        sales_email_res = send_email(Config.ADMIN_EMAIL, sales_subject, sales_body, id)
        
        # Send confirmation/acknowledgement email to customer
        customer_subject = f"Quotation Rejection Confirmed - Paper Plane ({updated_enquiry['enquiry_code']})"
        customer_body = format_customer_rejected_email(updated_enquiry, reason)
        cust_email_res = send_email(updated_enquiry['email'], customer_subject, customer_body, id)
        
        return jsonify({
            "message": "Quotation rejected successfully",
            "customer_email_status": cust_email_res["status"],
            "sales_email_status": sales_email_res["status"],
            "preview_data": {
                "customer": cust_email_res if cust_email_res["status"] == "Preview Mode" else None,
                "sales": sales_email_res if sales_email_res["status"] == "Preview Mode" else None
            }
        })
    except Exception as e:
        print(f"Error rejecting quotation: {e}")
        return jsonify({"error": str(e)}), 500
