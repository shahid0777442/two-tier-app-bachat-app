import os
from decimal import Decimal, InvalidOperation
import pymysql
from flask import Flask, render_template, request, redirect

app = Flask(__name__)
ready_table = False

def db():
    global ready_table
    conn = pymysql.connect(
        host=os.environ["DB_HOST"], user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"], database=os.environ["DB_NAME"],
        autocommit=True, connect_timeout=3)
    if not ready_table:
        with conn.cursor() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS goals(
                id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(100) NOT NULL,
                target DECIMAL(10,2) NOT NULL, saved DECIMAL(10,2) NOT NULL DEFAULT 0)""")
        ready_table = True
    return conn

def money(field):
    try:
        v = Decimal(request.form.get(field, ""))
        return v if v.is_finite() and 0 < v < 100000000 else None
    except InvalidOperation:
        return None

def run(sql, args):
    with db() as conn, conn.cursor() as c:
        c.execute(sql, args)
    return redirect("/")

@app.get("/")
def home():
    with db() as conn, conn.cursor() as c:
        c.execute("SELECT id,name,target,saved FROM goals ORDER BY id DESC")
        rows = c.fetchall()
    return render_template("index.html", rows=rows, pod=os.getenv("HOSTNAME"))

@app.post("/add")
def add():
    name, target = request.form.get("name", "").strip()[:100], money("target")
    if not name or target is None:
        return "Goal ka naam aur sahi target likhen", 400
    return run("INSERT INTO goals(name,target) VALUES(%s,%s)", (name, target))

@app.post("/save/<int:item>")
def save(item):
    amount = money("amount")
    if amount is None:
        return "Sahi amount likhen", 400
    return run("UPDATE goals SET saved=LEAST(saved+%s,99999999) WHERE id=%s", (amount, item))

@app.post("/delete/<int:item>")
def delete(item):
    return run("DELETE FROM goals WHERE id=%s", (item,))

@app.get("/healthz")
def healthz():
    return "ok"

@app.get("/ready")
def ready():
    try:
        db().close()
        return "ready"
    except Exception:
        return "database not ready", 503
