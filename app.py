import os
from flask import Flask, send_from_directory, jsonify
from flask_cors import CORS

from config import Config
from db import init_db, close_db_connection

# Import blueprints
from routes.auth import auth_bp
from routes.enquiries import enquiries_bp, UPLOAD_FOLDER
from routes.quotations import quotations_bp
from routes.dashboard import dashboard_bp
from routes.ai import ai_bp
from routes.export import export_bp
from routes.email_routes import email_routes_bp

app = Flask(__name__)

# Configure CORS to allow frontend origin
CORS(app)

# Register blueprints directly
app.register_blueprint(auth_bp)
app.register_blueprint(enquiries_bp)
app.register_blueprint(quotations_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(ai_bp)
app.register_blueprint(export_bp)
app.register_blueprint(email_routes_bp)

# Serve uploaded logos
@app.route('/uploads/<path:filename>')
def serve_uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

# Healthcheck endpoint
@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        "status": "healthy",
        "service": "Corporate Bulk Gift Enquiry API",
        "email_configured": Config.is_email_configured(),
        "gemini_configured": Config.is_gemini_configured()
    })

@app.teardown_appcontext
def teardown_db(exception):
    close_db_connection()

# Initialize DB and start server
if __name__ == '__main__':
    # Initialize DB (creates database, tables and seed data if SQLite or MySQL is ready)
    init_db()
    
    port = int(os.environ.get("PORT", Config.PORT))
    print(f"Starting Paper Plane Backend on port {port}...")
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
