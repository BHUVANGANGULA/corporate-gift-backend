import csv
import datetime
from io import StringIO, BytesIO
from flask import Blueprint, send_file, jsonify
from db import execute_query

# ReportLab imports
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

export_bp = Blueprint('export', __name__)

@export_bp.route('/api/export/enquiries/csv', methods=['GET'])
def export_enquiries_csv():
    try:
        # Fetch all enquiries
        enquiries = execute_query(
            "SELECT enquiry_code, company_name, contact_person, email, phone, gift_category, quantity, budget_per_gift, branding_required, status, created_at FROM enquiries ORDER BY created_at DESC",
            fetch='all'
        )
        
        # Write to CSV in-memory
        si = StringIO()
        writer = csv.writer(si)
        
        # Header Row
        writer.writerow([
            "Enquiry ID", "Company Name", "Contact Person", "Email", "Phone", 
            "Gift Category", "Quantity", "Budget Per Gift", "Branding Required", 
            "Status", "Created Date"
        ])
        
        # Data Rows
        for e in enquiries:
            writer.writerow([
                e['enquiry_code'], e['company_name'], e['contact_person'], e['email'], e['phone'],
                e['gift_category'], e['quantity'], e['budget_per_gift'], e['branding_required'],
                e['status'], str(e['created_at'])
            ])
            
        output = BytesIO()
        output.write(si.getvalue().encode('utf-8'))
        output.seek(0)
        
        return send_file(
            output,
            as_attachment=True,
            download_name="Enquiries_Report.csv",
            mimetype="text/csv"
        )
    except Exception as e:
        print(f"Error exporting CSV: {e}")
        return jsonify({"error": str(e)}), 500

@export_bp.route('/api/export/enquiries/pdf', methods=['GET'])
def export_enquiries_pdf():
    try:
        enquiries = execute_query(
            "SELECT enquiry_code, company_name, contact_person, gift_category, quantity, budget_per_gift, status, created_at FROM enquiries ORDER BY created_at DESC",
            fetch='all'
        )
        
        buffer = BytesIO()
        
        # Use landscape orientation to fit columns comfortably
        doc = SimpleDocTemplate(
            buffer, 
            pagesize=landscape(letter),
            rightMargin=30,
            leftMargin=30,
            topMargin=30,
            bottomMargin=30
        )
        
        styles = getSampleStyleSheet()
        
        title_style = ParagraphStyle(
            'ReportTitle',
            parent=styles['Heading1'],
            fontName='Helvetica-Bold',
            fontSize=20,
            textColor=colors.HexColor('#0a192f'),
            spaceAfter=4
        )
        
        subtitle_style = ParagraphStyle(
            'ReportSub',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=10,
            textColor=colors.HexColor('#555555'),
            spaceAfter=15
        )
        
        cell_style = ParagraphStyle(
            'ReportCellText',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=8,
            textColor=colors.HexColor('#333333')
        )
        
        cell_bold_style = ParagraphStyle(
            'ReportCellBold',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=8,
            textColor=colors.white
        )
        
        story = []
        
        story.append(Paragraph("PAPER PLANE GIFTS - CORPORATE PORTAL", title_style))
        story.append(Paragraph(f"Enquiries Master Report | Generated on: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}", subtitle_style))
        story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#0a192f'), spaceAfter=15))
        
        # Table columns setup
        # Columns: Enquiry ID, Company, Contact, Category, Quantity, Budget, Status, Created Date
        table_headers = [
            Paragraph("<b>Enquiry ID</b>", cell_bold_style),
            Paragraph("<b>Company</b>", cell_bold_style),
            Paragraph("<b>Contact</b>", cell_bold_style),
            Paragraph("<b>Category</b>", cell_bold_style),
            Paragraph("<b>Qty</b>", cell_bold_style),
            Paragraph("<b>Budget (INR)</b>", cell_bold_style),
            Paragraph("<b>Status</b>", cell_bold_style),
            Paragraph("<b>Created Date</b>", cell_bold_style)
        ]
        
        table_data = [table_headers]
        
        for e in enquiries:
            created_date_str = str(e['created_at'])[:10] if e['created_at'] else 'N/A'
            table_data.append([
                Paragraph(e['enquiry_code'], cell_style),
                Paragraph(e['company_name'], cell_style),
                Paragraph(e['contact_person'], cell_style),
                Paragraph(e['gift_category'], cell_style),
                Paragraph(str(e['quantity']), cell_style),
                Paragraph(f"{e['budget_per_gift']:.2f}", cell_style),
                Paragraph(e['status'], cell_style),
                Paragraph(created_date_str, cell_style)
            ])
            
        # Total widths sum up to 732 (landscape letter width is 792 - 60 margins = 732)
        col_widths = [90, 110, 100, 110, 45, 75, 100, 102]
        t = Table(table_data, colWidths=col_widths)
        t.setStyle(TableStyle([
            ('GRID', (0,0), (-1,-1), 0.5, colors.lightgrey),
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0a192f')),
            ('PADDING', (0,0), (-1,-1), 5),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8f9fa')])
        ]))
        
        story.append(t)
        story.append(Spacer(1, 20))
        story.append(Paragraph(f"Total Enquiries Listed: {len(enquiries)}", ParagraphStyle('SummaryText', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=10)))
        
        doc.build(story)
        buffer.seek(0)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name="Corporate_Enquiries_Report.pdf",
            mimetype="application/pdf"
        )
    except Exception as e:
        print(f"Error exporting PDF: {e}")
        return jsonify({"error": str(e)}), 500
