import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from config import Config
from db import execute_query

from concurrent.futures import ThreadPoolExecutor

# Thread Pool for sending SMTP emails in the background
email_executor = ThreadPoolExecutor(max_workers=5)

def _async_smtp_send(to_email, subject, body, notification_id):
    """
    SMTP background task that logins and sends emails without blocking API thread.
    Updates the database notification status once done.
    """
    try:
        msg = MIMEMultipart()
        msg['From'] = Config.EMAIL_USER
        msg['To'] = to_email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'html'))

        print(f"[EMAIL] [ASYNC] Connecting to SMTP for notification ID {notification_id}...")
        server = smtplib.SMTP(Config.SMTP_SERVER, Config.SMTP_PORT, timeout=2)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(Config.EMAIL_USER, Config.EMAIL_PASS)
        server.sendmail(Config.EMAIL_USER, to_email, msg.as_string())
        server.quit()

        # Update db status to 'Sent'
        execute_query("UPDATE notifications SET status = 'Sent' WHERE id = %s", (notification_id,), commit=True)
        print(f"[EMAIL] [ASYNC] Email sent successfully to: {to_email} (Notification ID: {notification_id})")
    except Exception as e:
        error_msg = str(e)
        print(f"[EMAIL] [ASYNC] Email failed for {to_email}: {error_msg}")
        try:
            execute_query(
                "UPDATE notifications SET status = %s WHERE id = %s",
                (f"Failed: {error_msg[:100]}", notification_id),
                commit=True
            )
        except Exception as db_err:
            print(f"[EMAIL] [ASYNC] Failed to update fail status in DB: {db_err}")


def send_email(to_email, subject, body, enquiry_id=None):
    """
    Sends an email using Gmail SMTP (TLS on port 587) asynchronously in the background.
    If credentials are missing, falls back to 'Preview Mode' and logs to DB.
    """
    is_configured = Config.is_email_configured()

    print(f"[EMAIL] SMTP credentials loaded: {'yes' if is_configured else 'no'} | "
          f"USER={Config.EMAIL_USER or '(not set)'} | "
          f"SERVER={Config.SMTP_SERVER}:{Config.SMTP_PORT}")

    if is_configured:
        notification_id = None
        # Save notification to DB with 'Sending' status first
        try:
            db_res = execute_query(
                "INSERT INTO notifications (enquiry_id, recipient, subject, body, status) VALUES (%s, %s, %s, %s, %s)",
                (enquiry_id, to_email, subject, body, 'Sending'),
                commit=True
            )
            notification_id = db_res.get('lastrowid')
        except Exception as db_err:
            print(f"[EMAIL] Failed to log initial notification to DB: {db_err}")

        # Dispatch email task to thread pool
        if notification_id:
            email_executor.submit(_async_smtp_send, to_email, subject, body, notification_id)
        else:
            # Fallback if DB insert failed (send email anyway)
            print("[EMAIL] DB logging failed, dispatching SMTP task without ID...")
            def _async_smtp_send_fallback():
                try:
                    msg = MIMEMultipart()
                    msg['From'] = Config.EMAIL_USER
                    msg['To'] = to_email
                    msg['Subject'] = subject
                    msg.attach(MIMEText(body, 'html'))
                    server = smtplib.SMTP(Config.SMTP_SERVER, Config.SMTP_PORT, timeout=2)
                    server.ehlo()
                    server.starttls()
                    server.ehlo()
                    server.login(Config.EMAIL_USER, Config.EMAIL_PASS)
                    server.sendmail(Config.EMAIL_USER, to_email, msg.as_string())
                    server.quit()
                except Exception as e:
                    print(f"[EMAIL] [ASYNC-FALLBACK] Email failed: {e}")
            email_executor.submit(_async_smtp_send_fallback)

        return {
            "status": "Sent",
            "recipient": to_email,
            "subject": subject,
            "body": body,
            "error": None
        }
    else:
        print(f"[EMAIL] Preview Mode active — SMTP credentials are missing or invalid.")
        status = "Preview Mode"
        # Save the notification details in the database
        try:
            execute_query(
                "INSERT INTO notifications (enquiry_id, recipient, subject, body, status) VALUES (%s, %s, %s, %s, %s)",
                (enquiry_id, to_email, subject, body, status),
                commit=True
            )
        except Exception as db_err:
            print(f"[EMAIL] Failed to log notification to DB: {db_err}")

        return {
            "status": status,
            "recipient": to_email,
            "subject": subject,
            "body": body,
            "error": None
        }


def format_admin_notification(enquiry):
    """
    Format HTML email body for new enquiry alert sent to admin.
    """
    logo_branding = "Yes" if enquiry.get('branding_required') == 'Yes' else "No"
    return f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #0a192f; border-bottom: 2px solid #f5a623; padding-bottom: 10px;">
            Paper Plane - New Corporate Gift Enquiry Received
        </h2>
        <p>A new bulk corporate gift enquiry has been submitted. Details are below:</p>
        <table style="width: 100%; border-collapse: collapse; margin-top: 15px;">
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold; width: 30%;">Enquiry Code</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('enquiry_code')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Company Name</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('company_name')}</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Contact Person</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('contact_person')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Company Email</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('email')}</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Phone Number</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('phone')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Gift Category</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('gift_category')}</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Occasion</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('occasion')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Quantity</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('quantity')} units</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Budget Per Gift</td>
                <td style="padding: 8px; border: 1px solid #ddd;">INR {enquiry.get('budget_per_gift')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Branding Required</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{logo_branding}</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Expected Delivery Date</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('delivery_date')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Delivery Location</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('delivery_location')}</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Additional Requirements</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('message') or 'N/A'}</td>
            </tr>
        </table>
        <p style="margin-top: 20px;">Please login to the Admin Dashboard to action this enquiry.</p>
        <p style="color: #666; font-size: 12px; margin-top: 30px;">Sent automatically by Paper Plane Gifting Portal.</p>
    </body>
    </html>
    """

def format_customer_confirmation(enquiry):
    """
    Format HTML email body for confirmation sent to customer.
    """
    return f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #0a192f; border-bottom: 2px solid #f5a623; padding-bottom: 10px;">
            Thank You for Contacting Paper Plane!
        </h2>
        <p>Dear {enquiry.get('contact_person')},</p>
        <p>We have successfully received your bulk gifting enquiry for <strong>{enquiry.get('company_name')}</strong>.</p>
        <p>Our sales team is reviewing your requirements and will generate a custom package design and quotation for you shortly.</p>
        
        <div style="background-color: #f8f9fa; padding: 15px; border-left: 4px solid #f5a623; margin: 20px 0;">
            <strong style="color: #0a192f;">Your Tracking Details:</strong><br/>
            <strong>Enquiry ID / Code:</strong> {enquiry.get('enquiry_code')}<br/>
            <strong>Gift Category:</strong> {enquiry.get('gift_category')}<br/>
            <strong>Quantity:</strong> {enquiry.get('quantity')} units
        </div>
        
        <p>You can track the live progress of your enquiry on our portal using your Enquiry ID and company email address.</p>
        <p>If you have any urgent changes or questions, please reply directly to this email or call our support line.</p>
        
        <br/>
        <p>Best Regards,</p>
        <p><strong>Paper Plane Corporate Sales Team</strong><br/>
        Email: {Config.ADMIN_EMAIL}</p>
    </body>
    </html>
    """

def format_quotation_email(enquiry, quotation):
    """
    Format HTML email body for quotation sent to customer.
    """
    return f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #0a192f; border-bottom: 2px solid #f5a623; padding-bottom: 10px;">
            Corporate Gift Quotation - Paper Plane
        </h2>
        <p>Dear {enquiry.get('contact_person')},</p>
        <p>We are delighted to submit our quotation for your corporate bulk gift enquiry (Code: <strong>{enquiry.get('enquiry_code')}</strong>).</p>
        
        <table style="width: 100%; border-collapse: collapse; margin-top: 15px;">
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold; width: 40%;">Gift Category</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('gift_category')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Quantity</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('quantity')} units</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Unit Price (Basic)</td>
                <td style="padding: 8px; border: 1px solid #ddd;">INR {quotation.get('price_per_gift')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Packaging Cost (Total)</td>
                <td style="padding: 8px; border: 1px solid #ddd;">INR {quotation.get('packaging_cost')}</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Branding Cost (Total)</td>
                <td style="padding: 8px; border: 1px solid #ddd;">INR {quotation.get('branding_cost')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Delivery Cost (Total)</td>
                <td style="padding: 8px; border: 1px solid #ddd;">INR {quotation.get('delivery_cost')}</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Discount</td>
                <td style="padding: 8px; border: 1px solid #ddd;">- INR {quotation.get('discount_amount')} ({quotation.get('discount')} flat)</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Tax ({quotation.get('tax_percentage')}%)</td>
                <td style="padding: 8px; border: 1px solid #ddd;">INR {quotation.get('tax_amount')}</td>
            </tr>
            <tr style="background-color: #0a192f; color: #fff; font-weight: bold;">
                <td style="padding: 8px; border: 1px solid #ddd;">Total Quotation Amount</td>
                <td style="padding: 8px; border: 1px solid #ddd;">INR {quotation.get('final_amount')}</td>
            </tr>
        </table>
        
        <div style="background-color: #fff9e6; border: 1px solid #ffeeba; padding: 15px; margin: 20px 0; border-radius: 4px;">
            <strong>Validity:</strong> This quotation is valid until <strong>{quotation.get('valid_until')}</strong>.<br/>
            <strong>Notes:</strong> {quotation.get('notes') or 'None'}
        </div>
        
        <p>Please log in to the tracking page on our portal to review and approve/reject this quotation.</p>
        <p>If you approve, we will update the status to "Approved" and initiate production layout drafts.</p>
        
        <br/>
        <p>Best Regards,</p>
        <p><strong>Paper Plane Corporate Sales Team</strong><br/>
        Email: {Config.ADMIN_EMAIL}</p>
    </body>
    </html>
    """


def format_customer_approved_email(enquiry):
    """
    Format HTML email body for approval confirmation sent to customer.
    """
    return f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #22c55e; border-bottom: 2px solid #22c55e; padding-bottom: 10px;">
            Thank You for Approving the Quotation!
        </h2>
        <p>Dear {enquiry.get('contact_person')},</p>
        <p>Thank you for approving the quotation for your corporate bulk gifting enquiry for <strong>{enquiry.get('company_name')}</strong> (Code: <strong>{enquiry.get('enquiry_code')}</strong>).</p>
        
        <div style="background-color: #f0fdf4; padding: 15px; border-left: 4px solid #22c55e; margin: 20px 0; border-radius: 4px;">
            <strong>Status Update:</strong> Quotation Approved<br/>
            <strong>Enquiry ID / Code:</strong> {enquiry.get('enquiry_code')}<br/>
            <strong>Next Steps:</strong> Our sales team has been notified and we will initiate the next phases (production setup/layout design drafts) for your order shortly.
        </div>
        
        <p>You can continue to track the ongoing status of your order on our web portal.</p>
        <p>Thank you for choosing Paper Plane!</p>
        
        <br/>
        <p>Best Regards,</p>
        <p><strong>Paper Plane Corporate Sales Team</strong><br/>
        Email: {Config.ADMIN_EMAIL}</p>
    </body>
    </html>
    """


def format_sales_approved_email(enquiry):
    """
    Format HTML email body for quotation approval sent to admin/sales team.
    """
    return f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #22c55e; border-bottom: 2px solid #22c55e; padding-bottom: 10px;">
            Notification: Customer Approved Quotation
        </h2>
        <p>Hello Sales Team,</p>
        <p>A customer has approved their gift quotation. Details are as follows:</p>
        <table style="width: 100%; border-collapse: collapse; margin-top: 15px;">
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold; width: 40%;">Enquiry Code</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('enquiry_code')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Company Name</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('company_name')}</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Contact Person</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('contact_person')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Category / Quantity</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('gift_category')} ({enquiry.get('quantity')} units)</td>
            </tr>
        </table>
        <p style="margin-top: 20px;">Please log in to the Admin Dashboard to coordinate the next steps.</p>
        <p style="color: #666; font-size: 12px; margin-top: 30px;">Sent automatically by Paper Plane Gifting Portal.</p>
    </body>
    </html>
    """


def format_sales_changes_requested_email(enquiry, changes):
    """
    Format HTML email body for change requests sent to admin/sales team.
    """
    return f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #f59e0b; border-bottom: 2px solid #f59e0b; padding-bottom: 10px;">
            Notification: Customer Requested Quotation Modifications
        </h2>
        <p>Hello Sales Team,</p>
        <p>A customer has requested changes to their quotation. Details are as follows:</p>
        <table style="width: 100%; border-collapse: collapse; margin-top: 15px;">
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold; width: 40%;">Enquiry Code</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('enquiry_code')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Company Name</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('company_name')}</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Contact Person</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('contact_person')}</td>
            </tr>
        </table>
        
        <div style="background-color: #fffbeb; padding: 15px; border-left: 4px solid #f59e0b; margin: 20px 0; border-radius: 4px; font-size: 0.95rem;">
            <strong>Requested Modifications:</strong><br/>
            <p style="white-space: pre-wrap; margin-top: 5px; color: #333;">{changes}</p>
        </div>
        
        <p style="margin-top: 20px;">Please log in to the Admin Dashboard to edit and regenerate the quotation.</p>
        <p style="color: #666; font-size: 12px; margin-top: 30px;">Sent automatically by Paper Plane Gifting Portal.</p>
    </body>
    </html>
    """


def format_sales_rejected_email(enquiry, reason):
    """
    Format HTML email body for quotation rejection sent to admin/sales team.
    """
    return f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #ef4444; border-bottom: 2px solid #ef4444; padding-bottom: 10px;">
            Notification: Customer Rejected Quotation
        </h2>
        <p>Hello Sales Team,</p>
        <p>A customer has rejected their gift quotation. Details are as follows:</p>
        <table style="width: 100%; border-collapse: collapse; margin-top: 15px;">
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold; width: 40%;">Enquiry Code</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('enquiry_code')}</td>
            </tr>
            <tr>
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Company Name</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('company_name')}</td>
            </tr>
            <tr style="background-color: #f8f9fa;">
                <td style="padding: 8px; border: 1px solid #ddd; font-weight: bold;">Contact Person</td>
                <td style="padding: 8px; border: 1px solid #ddd;">{enquiry.get('contact_person')}</td>
            </tr>
        </table>
        
        <div style="background-color: #fef2f2; padding: 15px; border-left: 4px solid #ef4444; margin: 20px 0; border-radius: 4px; font-size: 0.95rem;">
            <strong>Rejection Reason:</strong><br/>
            <p style="white-space: pre-wrap; margin-top: 5px; color: #333;">{reason or 'No reason provided.'}</p>
        </div>
        
        <p style="margin-top: 20px;">Please check the Admin Dashboard for customer records.</p>
        <p style="color: #666; font-size: 12px; margin-top: 30px;">Sent automatically by Paper Plane Gifting Portal.</p>
    </body>
    </html>
    """


def format_customer_rejected_email(enquiry, reason):
    """
    Format HTML email body for rejection acknowledgement sent to customer.
    """
    return f"""
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #ef4444; border-bottom: 2px solid #ef4444; padding-bottom: 10px;">
            Quotation Rejection Confirmed
        </h2>
        <p>Dear {enquiry.get('contact_person')},</p>
        <p>This email is to acknowledge that you have rejected the quotation generated for your corporate bulk gifting enquiry for <strong>{enquiry.get('company_name')}</strong> (Code: <strong>{enquiry.get('enquiry_code')}</strong>).</p>
        
        {f'''<div style="background-color: #fdf2f8; padding: 15px; border-left: 4px solid #db2777; margin: 20px 0; border-radius: 4px;">
            <strong>Rejection Reason noted:</strong> {reason}
        </div>''' if reason else ''}
        
        <p>If you made a mistake or would like to explore alternative products/pricing to match your procurement specifications, please feel free to reach out to us by replying directly to this email.</p>
        <p>Thank you for your time and interest in Paper Plane!</p>
        
        <br/>
        <p>Best Regards,</p>
        <p><strong>Paper Plane Corporate Sales Team</strong><br/>
        Email: {Config.ADMIN_EMAIL}</p>
    </body>
    </html>
    """
