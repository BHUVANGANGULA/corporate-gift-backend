import json
from flask import Blueprint, request, jsonify
from config import Config
from db import execute_query

try:
    import google.generativeai as genai
except Exception:
    genai = None

ai_bp = Blueprint('ai', __name__)

def run_rule_based_fallback(enquiry):
    """
    Implements the deterministic rule-based fallback logic.
    This logic handles cases where Gemini API is not configured or fails.
    It utilizes client constraints like budget, quantity, occasion, and branding to generate recommendations.
    """
    # [Internship Review Note: Extracting core inputs from the client enquiry to apply matching business rules]
    budget = float(enquiry.get('budget_per_gift', 0))
    quantity = int(enquiry.get('quantity', 0))
    branding = enquiry.get('branding_required', 'No')
    occasion = enquiry.get('occasion', '').lower()
    category = enquiry.get('gift_category', '')

    # 1. Recommended Package & Price Range (Rule-based on BUDGET per gift)
    # [Internship Review Note: Tiered pricing rules mapping budget thresholds to specific product packages]
    if budget < 500:
        recommended_package = "Economy Gift Pack"
        estimated_price_range = f"INR {budget * 0.9:.0f} - {budget * 1.0:.0f}"
        suggested_items = "Logo printed ball pen, eco-friendly cork notepad, key chain, and standard paper bag."
        reason = f"Fits well within the budget of INR {budget} per gift, providing basic useful utilities."
    elif budget <= 1500:
        recommended_package = "Premium Employee Kit"
        estimated_price_range = f"INR {budget * 0.9:.0f} - {budget * 1.0:.0f}"
        suggested_items = "Stainless steel double-walled flask, hardbound notebook, premium metal roller pen, and laptop sleeve."
        reason = f"Excellent middle-tier budget of INR {budget} allowing durable and high-utility everyday items."
    else:
        recommended_package = "Executive Gift Box"
        estimated_price_range = f"INR {budget * 0.85:.0f} - {budget * 0.95:.0f}"
        suggested_items = "Wireless power bank (10000mAh), leather cardholder, branded Polo T-shirt, and premium assorted chocolates box."
        reason = f"Premium budget of INR {budget} allows high-end premium products suitable for executives and VIP clients."

    # 2. Occasion Specific items (Rule-based on OCCASION keyword matching)
    # [Internship Review Note: Appending holiday/event items based on string matching on the occasion name]
    if "diwali" in occasion:
        suggested_items += " Plus brass diya, premium dry fruits pack (200g), and designer greeting card."
        reason += " Enhanced with Diwali festival thematic gifts."
    elif "onboarding" in occasion or "welcome" in occasion:
        suggested_items += " Plus Welcome Letter, lanyard, and tech cable organizer."
        reason += " Curated specifically for employee onboarding utility."
    elif "event" in occasion or "giveaway" in occasion:
        suggested_items += " Plus eco-friendly seed pencils and custom fridge magnets."
        reason += " Designed for lightweight distribution at large events."

    # 3. Branding Suggestion (Rule-based on BRANDING requirement)
    # [Internship Review Note: Standardizing customizations recommendations based on client branding preference]
    if branding == 'Yes':
        branding_suggestion = "Recommend screen-printing the company logo on notebooks and mugs, laser engraving on metal pens/flasks, and custom printed ribbon boxes."
    else:
        branding_suggestion = "No special logo branding requested, standard elegant packaging will be used."

    # 4. Priority Level (Rule-based on QUANTITY and TOTAL VALUE thresholds)
    # [Internship Review Note: CRM Lead qualification logic. Higher volume or budget value marks lead as higher priority]
    if quantity >= 500 or (quantity * budget) >= 200000:
        priority_level = "High"
    elif quantity >= 100 or (quantity * budget) >= 50000:
        priority_level = "Medium"
    else:
        priority_level = "Low"

    # 5. Follow-up Message (Deterministic template generation)
    followup_message = f"""Dear {enquiry.get('contact_person')},

I hope you are doing well. 

Thank you for reaching out to Paper Plane with your bulk gifting enquiry for {enquiry.get('company_name')}. We are excited about the opportunity to partner with you.

Based on your requirement for {quantity} units of {category} for the occasion of {enquiry.get('occasion')} with a budget of INR {budget}/gift, we have customized a proposal for you. We suggest our "{recommended_package}" featuring {suggested_items}

Please let us know a convenient time this week for a brief call to align on logo customization and final timelines.

Best Regards,
Paper Plane Corporate Sales Team"""

    # 6. Quotation Summary (Deterministic summary generation)
    quotation_summary = f"Corporate Lead for {enquiry.get('company_name')} requesting {quantity} units of {category}. Suggested package is '{recommended_package}' with estimated unit range {estimated_price_range}. Estimated total value is INR {quantity * budget:.2f}."

    return {
        "recommended_package": recommended_package,
        "reason": reason,
        "suggested_items": suggested_items,
        "branding_suggestion": branding_suggestion,
        "estimated_price_range": estimated_price_range,
        "priority_level": priority_level,
        "followup_message": followup_message,
        "quotation_summary": quotation_summary
    }

def run_gemini_generation(enquiry, prompt_type="all", extra_context=""):
    """
    Executes prompt on Gemini API. Falls back to rule-based logic if error occurs.
    """
    # [Internship Review Note: Safety Guard. If python SDK module is not installed or API key is absent, fallback immediately]
    if not Config.is_gemini_configured() or genai is None:
        return run_rule_based_fallback(enquiry)
        
    try:
        # [Internship Review Note: Standard Gemini API initialization and model selection]
        genai.configure(api_key=Config.GEMINI_API_KEY)
        model = genai.GenerativeModel('gemini-1.5-flash')
        
        # Build prompt based on details
        enquiry_str = json.dumps(enquiry, default=str)
        
        # [Internship Review Note: System prompt enforces the return format structure (JSON) and output constraints]
        system_prompt = (
            "You are an AI Sales Assistant for 'Paper Plane' corporate gifting platform. "
            "Given the client's corporate enquiry details, generate recommendations. "
            "Return JSON matching this exact layout:\n"
            "{\n"
            "  \"recommended_package\": \"Name of suggested package\",\n"
            "  \"reason\": \"Why this is suggested based on budget and quantity\",\n"
            "  \"suggested_items\": \"Bullet list of 4-5 items\",\n"
            "  \"branding_suggestion\": \"Suggestions on logo placement, embossing, or packaging\",\n"
            "  \"estimated_price_range\": \"Estimated range per hamper\",\n"
            "  \"priority_level\": \"High / Medium / Low based on scale\",\n"
            "  \"followup_message\": \"A polite, professional email draft to follow up with the client\",\n"
            "  \"quotation_summary\": \"A short summary paragraph of the client requirements and suggested proposal\"\n"
            "}\n"
            "Ensure the output is clean JSON without formatting markdown backticks or text wrapper."
        )
        
        full_prompt = f"{system_prompt}\n\nClient Enquiry Details:\n{enquiry_str}\n\nExtra Context: {extra_context}"
        
        # [Internship Review Note: Invoke Gemini API model generation]
        response = model.generate_content(full_prompt)
        text = response.text.strip()
        
        # Strip code markdown if Gemini included it
        if text.startswith("```"):
            text = text.replace("```json", "", 1).replace("```", "", 1).strip()
            
        data = json.loads(text)
        return data
    except Exception as e:
        # [Internship Review Note: Robustness check. Any failure in network, authorization, quota, or JSON formatting will fall back to local rules]
        print(f"Gemini API execution failed, using rule-based fallback. Error: {e}")
        return run_rule_based_fallback(enquiry)

@ai_bp.route('/api/ai/suggest-gifts', methods=['POST'])
def suggest_gifts():
    data = request.get_json() or {}
    enquiry_id = data.get('enquiry_id')
    
    if not enquiry_id:
        return jsonify({"error": "enquiry_id is required"}), 400
        
    enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (enquiry_id,), fetch='one')
    if not enquiry:
        return jsonify({"error": "Enquiry not found"}), 404
        
    # Run Generation
    ai_data = run_gemini_generation(enquiry)
    
    # Save/Update in ai_suggestions table
    existing = execute_query("SELECT id FROM ai_suggestions WHERE enquiry_id = %s", (enquiry_id,), fetch='one')
    
    if existing:
        execute_query(
            """UPDATE ai_suggestions SET 
               recommended_package = %s, reason = %s, suggested_items = %s, 
               branding_suggestion = %s, estimated_price_range = %s, priority_level = %s, 
               followup_message = %s, quotation_summary = %s 
               WHERE enquiry_id = %s""",
            (ai_data['recommended_package'], ai_data['reason'], ai_data['suggested_items'],
             ai_data['branding_suggestion'], ai_data['estimated_price_range'], ai_data['priority_level'],
             ai_data['followup_message'], ai_data['quotation_summary'], enquiry_id),
            commit=True
        )
    else:
        execute_query(
            """INSERT INTO ai_suggestions 
               (enquiry_id, recommended_package, reason, suggested_items, branding_suggestion, estimated_price_range, priority_level, followup_message, quotation_summary) 
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (enquiry_id, ai_data['recommended_package'], ai_data['reason'], ai_data['suggested_items'],
             ai_data['branding_suggestion'], ai_data['estimated_price_range'], ai_data['priority_level'],
             ai_data['followup_message'], ai_data['quotation_summary']),
            commit=True
        )
        
    # Also update priority in enquiries table if priority is detected
    execute_query("UPDATE enquiries SET priority = %s WHERE id = %s", (ai_data['priority_level'], enquiry_id), commit=True)
        
    return jsonify(ai_data)

@ai_bp.route('/api/ai/followup-message', methods=['POST'])
def followup_message():
    data = request.get_json() or {}
    enquiry_id = data.get('enquiry_id')
    
    if not enquiry_id:
        return jsonify({"error": "enquiry_id is required"}), 400
        
    enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (enquiry_id,), fetch='one')
    if not enquiry:
        return jsonify({"error": "Enquiry not found"}), 404
        
    # Generate follow-up message specifically
    ai_data = run_gemini_generation(enquiry, prompt_type="followup")
    
    # Save follow-up message in db
    execute_query(
        "UPDATE ai_suggestions SET followup_message = %s WHERE enquiry_id = %s",
        (ai_data['followup_message'], enquiry_id),
        commit=True
    )
    
    return jsonify({"followup_message": ai_data['followup_message']})

@ai_bp.route('/api/ai/quotation-summary', methods=['POST'])
def quotation_summary():
    data = request.get_json() or {}
    enquiry_id = data.get('enquiry_id')
    
    if not enquiry_id:
        return jsonify({"error": "enquiry_id is required"}), 400
        
    enquiry = execute_query("SELECT * FROM enquiries WHERE id = %s", (enquiry_id,), fetch='one')
    if not enquiry:
        return jsonify({"error": "Enquiry not found"}), 404
        
    # Generate quotation summary specifically
    ai_data = run_gemini_generation(enquiry, prompt_type="summary")
    
    # Save quotation summary in db
    execute_query(
        "UPDATE ai_suggestions SET quotation_summary = %s WHERE enquiry_id = %s",
        (ai_data['quotation_summary'], enquiry_id),
        commit=True
    )
    
    return jsonify({"quotation_summary": ai_data['quotation_summary']})
