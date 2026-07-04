import collections
from flask import Blueprint, jsonify
from db import execute_query, DB_MODE

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/api/dashboard', methods=['GET'])
def get_dashboard_data():
    try:
        # 1. Total count
        total_res = execute_query("SELECT COUNT(*) as count FROM enquiries", fetch='one')
        total_enquiries = total_res['count'] if total_res else 0
        
        # 2. Counts by Status
        status_counts_res = execute_query("SELECT status, COUNT(*) as count FROM enquiries GROUP BY status", fetch='all')
        status_map = {
            "Pending": 0, "Under Review": 0, "Package Suggested": 0, 
            "Quotation Sent": 0, "Approved": 0, "Production": 0, 
            "Dispatched": 0, "Completed": 0, "Rejected": 0
        }
        for row in status_counts_res:
            status = row['status']
            if status in status_map:
                status_map[status] = row['count']
                
        # 3. Revenue calculations
        revenue_res = execute_query("SELECT SUM(final_amount) as total_revenue FROM quotations", fetch='one')
        estimated_revenue = float(revenue_res['total_revenue']) if revenue_res and revenue_res['total_revenue'] else 0.0
        
        # 4. Enquiries by Gift Category (for Pie Chart)
        category_counts_res = execute_query("SELECT gift_category, COUNT(*) as count FROM enquiries GROUP BY gift_category", fetch='all')
        category_data = []
        for row in category_counts_res:
            category_data.append({
                "name": row['gift_category'],
                "value": row['count']
            })
            
        # 5. Monthly Enquiry Trend (grouped in Python to ensure MySQL / SQLite dual-mode compatibility)
        all_dates = execute_query("SELECT created_at FROM enquiries ORDER BY created_at ASC", fetch='all')
        monthly_trend_map = collections.defaultdict(int)
        for row in all_dates:
            dt_str = str(row['created_at']) # e.g. "2026-06-14 10:27:00"
            if len(dt_str) >= 7:
                month_key = dt_str[:7] # Get "YYYY-MM"
                monthly_trend_map[month_key] += 1
                
        monthly_trend = []
        # Sort months chronologically
        for m_key in sorted(monthly_trend_map.keys()):
            monthly_trend.append({
                "month": m_key,
                "enquiries": monthly_trend_map[m_key]
            })
            
        # 6. Tables - Recent enquiries
        recent_enquiries = execute_query("SELECT * FROM enquiries ORDER BY created_at DESC LIMIT 5", fetch='all')
        
        # 7. Tables - High priority enquiries
        high_priority = execute_query("SELECT * FROM enquiries WHERE priority = 'High' ORDER BY created_at DESC LIMIT 5", fetch='all')
        
        # 8. Tables - Recent Activity (based on status_history join enquiries)
        recent_activity_res = execute_query(
            """SELECT h.created_at, h.status, h.notes, e.company_name, e.enquiry_code 
               FROM status_history h 
               JOIN enquiries e ON h.enquiry_id = e.id 
               ORDER BY h.created_at DESC LIMIT 5""",
            fetch='all'
        )
        
        return jsonify({
            "cards": {
                "total": total_enquiries,
                "statuses": status_map,
                "estimated_revenue": estimated_revenue
            },
            "charts": {
                "status_breakdown": [{"name": k, "value": v} for k, v in status_map.items() if v > 0],
                "category_breakdown": category_data,
                "monthly_trend": monthly_trend
            },
            "tables": {
                "recent_enquiries": recent_enquiries,
                "high_priority": high_priority,
                "recent_activity": recent_activity_res
            }
        })
    except Exception as e:
        print(f"Error loading dashboard: {e}")
        return jsonify({"error": str(e)}), 500
