from flask import Blueprint, request, jsonify
from routes.email_service import send_email
from config import Config
from db import execute_query

email_routes_bp = Blueprint('email_routes', __name__)

@email_routes_bp.route('/api/email/test', methods=['POST'])
def test_email():
    """
    Test endpoint — sends a test email to ADMIN_EMAIL to verify SMTP is working.
    Accepts an optional { "email": "override@example.com" } body to override recipient.
    Returns: { "success": true/false, "message": "..." }
    """
    if not Config.is_email_configured():
        return jsonify({
            "success": False,
            "message": "SMTP credentials are not configured. Please set EMAIL_USER and EMAIL_PASS in backend/.env"
        }), 400

    data = request.get_json() or {}
    # Default to ADMIN_EMAIL; allow optional override
    test_recipient = data.get('email', '').strip() or Config.ADMIN_EMAIL

    subject = "Paper Plane - SMTP Integration Test"
    body = """
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #0a192f; border-bottom: 2px solid #f5a623; padding-bottom: 10px;">
            Paper Plane SMTP Success ✓
        </h2>
        <p>This is a test email indicating that the Gmail SMTP App Password configuration is working correctly!</p>
        <p>If you see this, Paper Plane can successfully send real emails to your customers and sales administrators.</p>
        <br/>
        <p>Best Regards,</p>
        <p><strong>Paper Plane Technical Team</strong></p>
    </body>
    </html>
    """

    res = send_email(test_recipient, subject, body)

    if res["status"] == "Sent":
        return jsonify({
            "success": True,
            "message": "SMTP email sent successfully",
            "recipient": test_recipient
        })
    else:
        return jsonify({
            "success": False,
            "message": f"SMTP test failed — email went to Preview Mode. Error: {res.get('error', 'Unknown')}",
            "recipient": test_recipient,
            "preview": res
        }), 500



@email_routes_bp.route('/api/email/send-followup', methods=['POST'])
def send_followup_email():
    data = request.get_json() or {}
    enquiry_id = data.get('enquiry_id')
    custom_subject = data.get('subject', '').strip()
    custom_body = data.get('body', '').strip()
    
    if not all([enquiry_id, custom_subject, custom_body]):
        return jsonify({"error": "Missing required fields: enquiry_id, subject, body"}), 400
        
    try:
        enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (enquiry_id,), fetch='one')
        if not enquiry:
            return jsonify({"error": "Enquiry not found"}), 404
            
        # Convert newlines to HTML line breaks if body is plain text and doesn't contain HTML tags
        html_body = custom_body
        if "<p>" not in custom_body and "<html>" not in custom_body:
            html_body = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333; white-space: pre-wrap;">
                {custom_body.replace(chr(10), '<br/>')}
            </body>
            </html>
            """
            
        res = send_email(enquiry['email'], custom_subject, html_body, enquiry_id)
        
        # Log in status history
        execute_query(
            "INSERT INTO status_history (enquiry_id, status, notes, updated_by) VALUES (%s, %s, %s, %s)",
            (enquiry_id, enquiry['status'], f"Follow-up email sent to client: {custom_subject}", 'Admin Portal'),
            commit=True
        )
        
        return jsonify({
            "message": "Follow-up email processed successfully",
            "status": res["status"],
            "preview": res if res["status"] == "Preview Mode" else None
        })
    except Exception as e:
        print(f"Error sending follow up email: {e}")
        return jsonify({"error": str(e)}), 500


@email_routes_bp.route('/api/support-requests', methods=['POST'])
def submit_support_request():
    import datetime
    data = request.get_json() or {}
    customer_name = data.get('customer_name', '').strip()
    customer_email = data.get('customer_email', '').strip()
    subject = data.get('subject', '').strip()
    message = data.get('message', '').strip()
    
    if not all([customer_name, customer_email, subject, message]):
        return jsonify({"error": "Missing required fields"}), 400
        
    try:
        # Save support request to DB
        execute_query(
            "INSERT INTO support_requests (customer_name, customer_email, subject, message) VALUES (%s, %s, %s, %s)",
            (customer_name, customer_email, subject, message),
            commit=True
        )
        
        # Format date as DD-MM-YYYY hh:mm AM/PM
        submitted_at = datetime.datetime.now().strftime('%d-%m-%Y %I:%M %p')
        
        email_subject = "New Support Request Received"
        email_body = f"""Customer Name: {customer_name}<br/>
Customer Email: {customer_email}<br/><br/>
Subject:<br/>
{subject}<br/><br/>
Message:<br/>
{message}<br/><br/>
Submitted At:<br/>
{submitted_at}"""

        res = send_email("paperplane.bulkgifts@gmail.com", email_subject, email_body)
        
        if Config.is_email_configured() and res["status"] != "Sent":
            return jsonify({"error": f"SMTP sending failed: {res.get('error')}"}), 500
            
        return jsonify({"message": "Support request submitted successfully"}), 201
        
    except Exception as e:
        print(f"Error submitting support request: {e}")
        return jsonify({"error": str(e)}), 500
