Tata Capital - Agentic AI Demo (All-in-One Flask)

Files:
- app.py : Flask app implementing Master Agent and Worker Agents + mock services
- customers.json : synthetic dataset
- static/chat.html : simple chat frontend
- requirements.txt : dependencies

Run:
1. python3 -m venv venv
2. source venv/bin/activate   (Windows: venv\Scripts\activate)
3. pip install -r requirements.txt
4. FLASK_APP=app.py flask run --host=0.0.0.0 --port=5000
5. Open http://127.0.0.1:5000/static/chat.html