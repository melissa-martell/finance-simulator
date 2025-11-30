import os

from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import apology, login_required, lookup, usd

# Configure application
app = Flask(__name__)

# Custom filter
app.jinja_env.filters["usd"] = usd

# Configure session to use filesystem (instead of signed cookies)
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# Configure CS50 Library to use SQLite database
db = SQL("sqlite:///finance.db")


@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response

@app.route("/add_cash", methods=["GET", "POST"])
@login_required
def add_cash():
    if request.method == "POST":
        user_id = session["user_id"]
        users = db.execute("SELECT * FROM users WHERE id = ?", user_id)
        
        # Update user's chash
        try:
            new_chash = int(request.form.get("new_cash"))
        except ValueError:
            return apology("Invalid cash input", 400)

        if new_chash <= 0:
            return apology("Invalid cash input", 400)
        
        db.execute("UPDATE users SET cash = ? WHERE id = ?", new_chash + int(users[0]['cash']), user_id)

        return redirect("/")
    else:
        return render_template("add_cash.html")

@app.route("/")
@login_required
def index():
    user_id = session["user_id"]
    users = db.execute("SELECT * FROM users WHERE id = ?", user_id)

    # Get bought shares
    buy_shares = db.execute("SELECT symbol, SUM(shares), price FROM shares WHERE user_id = ? AND operation = 'buy' GROUP BY symbol", user_id)
    # Get deleted shares
    deleted_shares = db.execute("SELECT symbol, SUM(shares) FROM shares WHERE user_id = ? AND operation = 'sell' GROUP BY symbol", user_id)

    # Add total price of each share at the end pf the table
    total = 0
    for b_share in buy_shares:
        for del_share in deleted_shares:

            if b_share['symbol'] == del_share['symbol']:
                b_share['SUM(shares)'] -=  del_share['SUM(shares)']

        total += b_share['SUM(shares)'] * b_share['price']
        b_share['total_price'] = usd(float(b_share['SUM(shares)']) * float(b_share['price']))
        b_share['price'] = usd(b_share['price'])

    total_T = usd(users[0]['cash'] + total) 
        
    return render_template("index.html", shares=buy_shares, cash=usd(users[0]['cash']), total=total_T)


@app.route("/buy", methods=["GET", "POST"])
@login_required
def buy():
    #Buy shares of stock
    if request.method == "POST":
        quote = lookup(request.form.get("symbol"))

        if quote != None:

            try:
                if int(request.form.get("shares")) < 1:
                    return apology("Invalid number of shares", 400)
            except ValueError:
                return apology("Invalid number of shares", 400)
            
            user_id = session["user_id"]
            users = db.execute("SELECT * FROM users WHERE id = ?", user_id)

            if users[0]['cash'] < quote['price']:
                return apology("No Money", 400)
            
            # Get values from symbol
            symbol = quote['symbol']
            price = float(quote['price'])
            shares = float(request.form.get("shares"))


            # Insert share into shares table
            db.execute("INSERT INTO shares (user_id, symbol, price, shares, operation, date) VALUES (?, ?, ?, ?, 'buy', (datetime('now')))", user_id, symbol, price, shares)

            # Update user's chash
            new_chash = users[0]['cash'] - price * shares
            db.execute("UPDATE users SET cash = ? WHERE id = ?", new_chash, user_id)

            return redirect("/")
        
        else:
            return apology("Invalid symbol", 400)
    else:
        return render_template("buy.html")


@app.route("/history")
@login_required
def history():
    """Show history of transactions"""

    user_id = session["user_id"]
    history = db.execute("SELECT * FROM shares WHERE user_id = ? ORDER BY date", user_id)

    for share in history:
        if share['operation'] == 'sell':
            share['shares'] = '-' + str(share['shares'])
        share['price'] = usd(share['price'])

    return render_template("history.html", shares=history)

@app.route("/login", methods=["GET", "POST"])
def login():
    """Log user in"""

    # Forget any user_id
    session.clear()

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("must provide username", 403)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("must provide password", 403)

        # Query database for username
        rows = db.execute(
            "SELECT * FROM users WHERE username = ?", request.form.get("username")
        )

        # Ensure username exists and password is correct
        if len(rows) != 1 or not check_password_hash(
            rows[0]["hash"], request.form.get("password")
        ):
            return apology("invalid username and/or password", 403)

        # Remember which user has logged in
        session["user_id"] = rows[0]["id"]

        # Redirect user to home page
        return redirect("/")

    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("login.html")


@app.route("/logout")
def logout():
    """Log user out"""

    # Forget any user_id
    session.clear()

    # Redirect user to login form
    return redirect("/")


@app.route("/quote", methods=["GET", "POST"])
@login_required
def quote():
    """Get stock quote."""
    if request.method == "POST":
        quote = lookup(request.form.get("symbol"))
        if quote != None:
            return render_template("quoted.html", quote=quote, price=usd(quote['price']))
        else:
            return apology("Invalid symbol", 400)
    else:
        return render_template("quote.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register user"""
    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("must provide username", 400)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("must provide password", 400)
        
        # Ensure password confirmation was submitted
        elif not request.form.get("confirmation"):
            return apology("must provide password confirmation", 400)
        
        if request.form.get("confirmation") != request.form.get("password"):
            return apology("Password and confirmation must match", 400)
        
        username = request.form.get("username")
        password_hash = generate_password_hash(request.form.get("password"))

        try:
            db.execute(
            "INSERT INTO users (username, hash) VALUES (?, ?)", username, password_hash
        )
            return render_template("login.html")
        except ValueError:
            return apology("Username already exists", 400)

    else:
        return render_template("register.html")


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    #Sell shares of stock
    user_id = session["user_id"]

    if request.method == "POST":
        quote = lookup(request.form.get("symbol"))
        current_symbols = db.execute("SELECT symbol FROM shares WHERE user_id = ? GROUP BY symbol", user_id)

        if quote != None or quote['symbol'] not in current_symbols['symbol']:

            current_n_shares = db.execute("SELECT SUM(shares) FROM shares WHERE symbol = ? AND user_id = ?", quote['symbol'], user_id)

            try:
                if int(request.form.get("shares")) < 1 or int(request.form.get("shares")) > current_n_shares[0]['SUM(shares)']:
                    return apology("Invalid number of shares", 400)
            except ValueError:
                return apology("Invalid number of shares", 400)
            
            # Get values from symbol
            symbol = quote['symbol']
            price = float(quote['price'])
            shares = float(request.form.get("shares"))

            shares_by_symbol = db.execute("SELECT symbol, SUM(shares), price FROM shares WHERE user_id = ? GROUP BY symbol", user_id)

            for share in shares_by_symbol:
                if share['symbol'] == symbol:
                    share['SUM(shares)'] -= shares
                    if share['SUM(shares)'] <= 0:
                        db.execute("DELETE FROM shares WHERE symbol = ? AND user_id = ?", symbol, user_id)

            # Insert share into shares table
            db.execute("INSERT INTO shares (user_id, symbol, price, shares, operation, date) VALUES (?, ?, ?, ?, 'sell', (datetime('now')))", user_id, symbol, price, shares)

            # Update user's chash
            users = db.execute("SELECT * FROM users WHERE id = ?", user_id)
            new_chash = users[0]['cash'] + price * shares
            db.execute("UPDATE users SET cash = ? WHERE id = ?", new_chash, user_id)

            return redirect("/")
        
        else:
            return apology("Invalid symbol", 400)
    else:
        options = db.execute("SELECT symbol FROM shares WHERE user_id = ? AND operation = 'buy' GROUP BY symbol", user_id)
        return render_template("sell.html", options=options)
