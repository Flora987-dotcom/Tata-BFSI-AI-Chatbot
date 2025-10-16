
from flask import Flask, request, jsonify, send_from_directory
import json, math, os, uuid
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from datetime import datetime

app = Flask(__name__, static_folder='static', template_folder='static')

BASE_DIR = os.path.dirname(__file__)
with open(os.path.join(BASE_DIR, 'customers.json')) as f:
    CUSTOMERS = {c['phone']: c for c in json.load(f)}

# Mock services
@app.route('/mock/crm/customer/<phone>', methods=['GET'])
def mock_crm(phone):
    c = CUSTOMERS.get(phone)
    if c:
        return jsonify({"found": True, "customer": {"customer_id": c['customer_id'], "name": c['name'], "phone": c['phone'], "city": c['city']}})
    return jsonify({"found": False}), 404

@app.route('/mock/offer/<customer_id>', methods=['GET'])
def mock_offer(customer_id):
    for c in CUSTOMERS.values():
        if c['customer_id'] == customer_id:
            return jsonify({"preapproved_limit": c['preapproved_limit'], "interest_rate": 0.1499})
    return jsonify({"error":"not found"}),404

@app.route('/mock/credit/<customer_id>', methods=['GET'])
def mock_credit(customer_id):
    for c in CUSTOMERS.values():
        if c['customer_id'] == customer_id:
            return jsonify({"credit_score": c['credit_score']})
    return jsonify({"error":"not found"}),404

# Worker agents
@app.route('/agent/sales/present_offer', methods=['POST'])
def sales_present_offer():
    data = request.json
    phone = data.get('phone')
    cust = CUSTOMERS.get(phone)
    if not cust:
        return jsonify({"success":False, "message":"Customer not found in CRM."}), 404
    offer = {"preapproved_limit": cust['preapproved_limit'], "interest_rate": 0.1499, "message": f"Hi {cust['name']}, you have a pre-approved limit of ₹{cust['preapproved_limit']:,}."}
    return jsonify({"success":True, "offer":offer})

@app.route('/agent/verification/verify_phone', methods=['POST'])
def verification_verify_phone():
    data = request.json
    phone = data.get('phone')
    exists = phone in CUSTOMERS
    return jsonify({"verified": exists})

@app.route('/agent/underwrite', methods=['POST'])
def underwrite():
    data = request.json
    phone = data.get('phone')
    requested_amount = int(data.get('requested_amount',0))
    tenure_months = int(data.get('tenure_months',12))
    cust = CUSTOMERS.get(phone)
    if not cust:
        return jsonify({"decision":"REJECTED","reason":"Customer not found"})
    credit_score = cust['credit_score']
    pre = cust['preapproved_limit']
    salary = data.get('salary')
    if credit_score < 700:
        return jsonify({"decision":"REJECTED","reason":"Low credit score (<700)","credit_score": credit_score})
    if requested_amount <= pre:
        emi = compute_emi(requested_amount, tenure_months, 0.1499)
        return jsonify({"decision":"APPROVED","reason":"Within preapproved limit","emi":emi,"interest_rate":0.1499})
    if requested_amount <= 2*pre:
        if not salary:
            return jsonify({"decision":"PENDING_SALARY","reason":"Salary slip required","required":"salary_slip"})
        try:
            salary = float(salary)
        except:
            salary = float(cust.get('salary',0))
        emi = compute_emi(requested_amount, tenure_months, 0.1499)
        if emi <= 0.5 * salary:
            return jsonify({"decision":"APPROVED","reason":"EMI acceptable vs salary","emi":emi,"interest_rate":0.1499})
        else:
            return jsonify({"decision":"REJECTED","reason":"EMI > 50% salary","emi":emi,"salary":salary})
    return jsonify({"decision":"REJECTED","reason":"Requested amount too high"})

def compute_emi(principal, months, annual_rate):
    r = annual_rate/12.0
    if r == 0:
        return principal/months
    emi = principal * r * (1+r)**months / ((1+r)**months - 1)
    return round(emi,2)

PDF_DIR = os.path.join(BASE_DIR, 'generated_pdfs')
os.makedirs(PDF_DIR, exist_ok=True)

@app.route('/agent/sanction/generate', methods=['POST'])
def sanction_generate():
    data = request.json
    phone = data.get('phone')
    cust = CUSTOMERS.get(phone)
    if not cust:
        return jsonify({"success":False,"message":"Customer not found"}),404
    loan_amount = data.get('loan_amount')
    tenure_months = data.get('tenure_months')
    emi = data.get('emi')
    interest = data.get('interest_rate',0.1499)
    sanction_id = str(uuid.uuid4()).split('-')[0].upper()
    filename = f"sanction_{cust['customer_id']}_{sanction_id}.pdf"
    filepath = os.path.join(PDF_DIR, filename)
    c = canvas.Canvas(filepath, pagesize=A4)
    width, height = A4
    c.setFont("Helvetica-Bold", 14)
    c.drawString(60, height-80, "Tata Capital - Sanction Letter (Demo)")
    c.setFont("Helvetica", 11)
    c.drawString(60, height-110, f"Sanction ID: {sanction_id}")
    c.drawString(60, height-130, f"Date: {datetime.now().strftime('%Y-%m-%d')}")
    c.drawString(60, height-160, f"Customer Name: {cust['name']}")
    c.drawString(60, height-180, f"Customer ID: {cust['customer_id']}")
    c.drawString(60, height-200, f"Loan Amount: ₹{int(loan_amount):,}")
    c.drawString(60, height-220, f"Tenure (months): {tenure_months}")
    c.drawString(60, height-240, f"EMI: ₹{emi}")
    c.drawString(60, height-260, f"Interest Rate (annual): {interest*100:.2f}%")
    c.drawString(60, height-300, "This is a system-generated demo sanction letter for development and testing purposes only.")
    c.drawString(60, height-340, "Regards,")
    c.drawString(60, height-360, "Tata Capital - Demo Team")
    c.showPage()
    c.save()
    return jsonify({"success":True, "pdf": f"/pdfs/{filename}", "filename": filename})

@app.route('/pdfs/<path:filename>', methods=['GET'])
def serve_pdf(filename):
    return send_from_directory(PDF_DIR, filename, as_attachment=True)

@app.route('/master/apply', methods=['POST'])
def master_apply():
    data = request.json
    phone = data.get('phone')
    requested_amount = int(data.get('requested_amount',0))
    tenure_months = int(data.get('tenure_months',12))
    # Step 1: verify phone
    if not verification_verify_phone_internal(phone):
        return jsonify({"status":"FAILED","reason":"KYC verification failed"})
    cust = CUSTOMERS.get(phone)
    pre = cust['preapproved_limit']
    uw_payload = {"phone": phone, "requested_amount": requested_amount, "tenure_months": tenure_months}
    uw = underwrite_internal(uw_payload)
    if uw['decision'] == "REJECTED":
        return jsonify({"status":"REJECTED","reason":uw.get('reason'), "details": uw})
    if uw['decision'] == "PENDING_SALARY":
        salary = data.get('salary')
        if not salary:
            return jsonify({"status":"PENDING","reason":"Salary required","required":"salary_slip"})
        uw_payload['salary'] = salary
        uw = underwrite_internal(uw_payload)
        if uw['decision'] != "APPROVED":
            return jsonify({"status":"REJECTED","reason":uw.get('reason'), "details": uw})
    emi = uw.get('emi') or compute_emi(requested_amount, tenure_months, 0.1499)
    sanction_payload = {"phone": phone, "loan_amount": requested_amount, "tenure_months": tenure_months, "emi": emi, "interest_rate": 0.1499}
    gen = sanction_generate_internal(sanction_payload)
    if gen.get('success'):
        return jsonify({"status":"APPROVED","sanction_pdf": gen.get('pdf'), "emi": emi})
    return jsonify({"status":"ERROR","reason":"Failed to generate sanction letter"})

def verification_verify_phone_internal(phone):
    return phone in CUSTOMERS

def underwrite_internal(payload):
    phone = payload.get('phone')
    requested_amount = int(payload.get('requested_amount',0))
    tenure_months = int(payload.get('tenure_months',12))
    cust = CUSTOMERS.get(phone)
    credit_score = cust['credit_score']
    pre = cust['preapproved_limit']
    salary = payload.get('salary')
    if credit_score < 700:
        return {"decision":"REJECTED","reason":"Low credit score (<700)","credit_score": credit_score}
    if requested_amount <= pre:
        emi = compute_emi(requested_amount, tenure_months, 0.1499)
        return {"decision":"APPROVED","reason":"Within preapproved limit","emi": emi, "interest_rate":0.1499}
    if requested_amount <= 2*pre:
        if not salary:
            return {"decision":"PENDING_SALARY","reason":"Salary slip required","required":"salary_slip"}
        try:
            salary = float(salary)
        except:
            salary = float(cust.get('salary',0))
        emi = compute_emi(requested_amount, tenure_months, 0.1499)
        if emi <= 0.5 * salary:
            return {"decision":"APPROVED","reason":"EMI acceptable vs salary","emi":emi,"interest_rate":0.1499}
        else:
            return {"decision":"REJECTED","reason":"EMI > 50% salary","emi":emi,"salary":salary}
    return {"decision":"REJECTED","reason":"Requested amount too high"}

def sanction_generate_internal(payload):
    phone = payload.get('phone')
    cust = CUSTOMERS.get(phone)
    if not cust:
        return {"success":False}
    loan_amount = payload.get('loan_amount')
    tenure_months = payload.get('tenure_months')
    emi = payload.get('emi')
    interest = payload.get('interest_rate',0.1499)
    import uuid
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from datetime import datetime
    pdf_dir = os.path.join(BASE_DIR, 'generated_pdfs')
    os.makedirs(pdf_dir, exist_ok=True)
    sanction_id = str(uuid.uuid4()).split('-')[0].upper()
    filename = f"sanction_{cust['customer_id']}_{sanction_id}.pdf"
    filepath = os.path.join(pdf_dir, filename)
    c = canvas.Canvas(filepath, pagesize=A4)
    width, height = A4
    c.setFont("Helvetica-Bold", 14)
    c.drawString(60, height-80, "Tata Capital - Sanction Letter (Demo)")
    c.setFont("Helvetica", 11)
    c.drawString(60, height-110, f"Sanction ID: {sanction_id}")
    c.drawString(60, height-130, f"Date: {datetime.now().strftime('%Y-%m-%d')}")
    c.drawString(60, height-160, f"Customer Name: {cust['name']}")
    c.drawString(60, height-180, f"Customer ID: {cust['customer_id']}")
    c.drawString(60, height-200, f"Loan Amount: ₹{int(loan_amount):,}")
    c.drawString(60, height-220, f"Tenure (months): {tenure_months}")
    c.drawString(60, height-240, f"EMI: ₹{emi}")
    c.drawString(60, height-260, f"Interest Rate (annual): {interest*100:.2f}%")
    c.drawString(60, height-300, "This is a system-generated demo sanction letter for development and testing purposes only.")
    c.drawString(60, height-340, "Regards,")
    c.drawString(60, height-360, "Tata Capital - Demo Team")
    c.showPage()
    c.save()
    return {"success":True, "pdf": f"/pdfs/{filename}", "filename": filename}

if __name__ == '__main__':
    # Run dev server
    app.run(host='0.0.0.0', port=5000, debug=True)
