"""
Demo application for evaluation of the Test Automation Agent.

Tiny FastAPI+HTML app with login, product list, cart, checkout.
Environment variable BUG switches specific behaviour bugs on/off:
  BUG=wrong_total          - cart shows wrong total
  BUG=no_error_banner      - missing error message on failed login
  BUG=submit_disabled      - checkout submit button stays disabled
  BUG=login_accepts_any_password - login succeeds for any password

Run: uvicorn demo_app.app:app --port 8080
"""

import os
import logging
from fastapi import FastAPI, Request, Form, Response, Cookie
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from typing import Optional

logger = logging.getLogger(__name__)

BUG = os.environ.get("BUG", "")

USERS = {
    "user@example.com": "password123",
    "admin@example.com": "admin456",
}

PRODUCTS = [
    {"id": 1, "name": "Widget A", "price": 9.99},
    {"id": 2, "name": "Widget B", "price": 14.99},
    {"id": 3, "name": "Gadget X", "price": 29.99},
    {"id": 4, "name": "Gadget Y", "price": 49.99},
]

SESSIONS: dict[str, str] = {}  # session_token -> email

app = FastAPI(title="Demo App", description="Evaluation target for TA Agent")


def _get_current_user(session: Optional[str] = None) -> Optional[str]:
    if session and session in SESSIONS:
        return SESSIONS[session]
    return None


def _html_page(title: str, body: str, nav: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{title} - Demo Shop</title>
  <style>
    body {{ font-family: sans-serif; margin: 0; padding: 0; }}
    nav {{ background: #333; color: #fff; padding: 10px 20px; display: flex; gap: 20px; align-items: center; }}
    nav a {{ color: #fff; text-decoration: none; }}
    nav a:hover {{ text-decoration: underline; }}
    main {{ padding: 20px; }}
    .error {{ color: red; background: #fee; border: 1px solid red; padding: 8px; margin-bottom: 12px; border-radius: 4px; }}
    .success {{ color: green; background: #efe; border: 1px solid green; padding: 8px; margin-bottom: 12px; border-radius: 4px; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #ccc; padding: 8px 12px; text-align: left; }}
    th {{ background: #f5f5f5; }}
    button, input[type=submit] {{ padding: 8px 16px; background: #0070f3; color: #fff; border: none; border-radius: 4px; cursor: pointer; }}
    button:disabled, input[type=submit]:disabled {{ background: #999; cursor: not-allowed; }}
    button:hover:not(:disabled) {{ background: #005bb5; }}
    input[type=text], input[type=email], input[type=password] {{ padding: 8px; border: 1px solid #ccc; border-radius: 4px; width: 250px; }}
    label {{ display: block; margin-bottom: 6px; font-weight: bold; }}
    .form-group {{ margin-bottom: 16px; }}
  </style>
</head>
<body>
  <nav>
    <strong>Demo Shop</strong>
    {nav}
  </nav>
  <main>
    <h1>{title}</h1>
    {body}
  </main>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
async def home(request: Request, session: Optional[str] = Cookie(default=None)):
    user = _get_current_user(session)
    if user:
        nav = f'<a href="/products">Products</a><a href="/cart">Cart</a><a href="/logout">Logout ({user})</a>'
        body = f'<p>Welcome, {user}! <a href="/products">Browse products</a>.</p>'
    else:
        nav = '<a href="/login">Login</a>'
        body = '<p>Please <a href="/login">log in</a> to shop.</p>'
    return _html_page("Home", body, nav)


@app.get("/login", response_class=HTMLResponse)
async def login_page(error: str = "", session: Optional[str] = Cookie(default=None)):
    user = _get_current_user(session)
    if user:
        return RedirectResponse("/products", status_code=302)

    error_html = ""
    if error:
        if BUG == "no_error_banner":
            # BUG: no error message shown
            error_html = ""
        else:
            error_html = f'<div class="error" role="alert" id="login-error">{error}</div>'

    body = f"""
    {error_html}
    <form method="post" action="/login">
      <div class="form-group">
        <label for="email">Email</label>
        <input type="email" id="email" name="email" required />
      </div>
      <div class="form-group">
        <label for="password">Password</label>
        <input type="password" id="password" name="password" required />
      </div>
      <button type="submit">{"Sign In" if BUG != "rename_login_button" else "Authenticate"}</button>
    </form>
    """
    return _html_page("Login", body, '<a href="/login">Login</a>')


@app.post("/login", response_class=HTMLResponse)
async def login_submit(
    response: Response,
    email: str = Form(...),
    password: str = Form(...),
):
    import secrets

    if BUG == "login_accepts_any_password":
        # BUG: accepts any password if email exists
        if email in USERS:
            token = secrets.token_hex(32)
            SESSIONS[token] = email
            resp = RedirectResponse("/products", status_code=302)
            resp.set_cookie("session", token, httponly=True, samesite="lax")
            return resp
        else:
            return RedirectResponse(f"/login?error=Invalid+credentials", status_code=302)
    else:
        if USERS.get(email) == password:
            token = secrets.token_hex(32)
            SESSIONS[token] = email
            resp = RedirectResponse("/products", status_code=302)
            resp.set_cookie("session", token, httponly=True, samesite="lax")
            return resp
        else:
            return RedirectResponse("/login?error=Invalid+email+or+password", status_code=302)


@app.get("/logout")
async def logout(session: Optional[str] = Cookie(default=None)):
    if session and session in SESSIONS:
        del SESSIONS[session]
    resp = RedirectResponse("/login", status_code=302)
    resp.delete_cookie("session")
    return resp


@app.get("/products", response_class=HTMLResponse)
async def product_list(session: Optional[str] = Cookie(default=None)):
    user = _get_current_user(session)
    if not user:
        return RedirectResponse("/login", status_code=302)

    rows = "".join(
        f"""<tr>
          <td>{p["name"]}</td>
          <td>${p["price"]:.2f}</td>
          <td>
            <form method="post" action="/cart/add">
              <input type="hidden" name="product_id" value="{p["id"]}" />
              <button type="submit">Add to cart</button>
            </form>
          </td>
        </tr>"""
        for p in PRODUCTS
    )

    cart_link = '<a href="/cart">Cart</a>' if BUG != "move_cart_link" else ""
    nav = f'{cart_link}<a href="/logout">Logout ({user})</a>'
    body = f"""
    <table>
      <thead><tr><th>Product</th><th>Price</th><th>Action</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
    {"" if BUG == "move_cart_link" else ""}
    """
    return _html_page("Products", body, f'<a href="/products">Products</a>{nav}')


CART: dict[str, list[int]] = {}  # email -> list of product_ids


@app.post("/cart/add")
async def cart_add(product_id: int = Form(...), session: Optional[str] = Cookie(default=None)):
    user = _get_current_user(session)
    if not user:
        return RedirectResponse("/login", status_code=302)
    CART.setdefault(user, []).append(product_id)
    return RedirectResponse("/cart", status_code=302)


@app.get("/cart", response_class=HTMLResponse)
async def cart_page(session: Optional[str] = Cookie(default=None)):
    user = _get_current_user(session)
    if not user:
        return RedirectResponse("/login", status_code=302)

    items = CART.get(user, [])
    product_map = {p["id"]: p for p in PRODUCTS}
    total = sum(product_map[pid]["price"] for pid in items if pid in product_map)

    if BUG == "wrong_total":
        # BUG: total is always off by 1
        displayed_total = total + 1.00
    else:
        displayed_total = total

    rows = "".join(
        f"<tr><td>{product_map[pid]['name']}</td><td>${product_map[pid]['price']:.2f}</td></tr>"
        for pid in items
        if pid in product_map
    )
    if not rows:
        rows = '<tr><td colspan="2">Cart is empty</td></tr>'

    nav = '<a href="/products">Products</a><a href="/cart">Cart</a><a href="/logout">Logout</a>'
    body = f"""
    <table>
      <thead><tr><th>Product</th><th>Price</th></tr></thead>
      <tbody>{rows}</tbody>
      <tfoot><tr><td><strong>Total</strong></td><td id="cart-total"><strong>${displayed_total:.2f}</strong></td></tr></tfoot>
    </table>
    <a href="/checkout"><button style="margin-top:12px">Proceed to Checkout</button></a>
    """
    return _html_page("Cart", body, nav)


@app.get("/checkout", response_class=HTMLResponse)
async def checkout_page(session: Optional[str] = Cookie(default=None)):
    user = _get_current_user(session)
    if not user:
        return RedirectResponse("/login", status_code=302)

    if BUG == "submit_disabled":
        # BUG: submit button is always disabled
        submit_disabled = "disabled"
    else:
        submit_disabled = ""

    nav = '<a href="/products">Products</a><a href="/cart">Cart</a><a href="/logout">Logout</a>'
    body = f"""
    <form method="post" action="/checkout">
      <div class="form-group">
        <label for="name">Full Name</label>
        <input type="text" id="name" name="name" required />
      </div>
      <div class="form-group">
        <label for="address">Shipping Address</label>
        <input type="text" id="address" name="address" required />
      </div>
      <div class="form-group">
        <label for="card">Card Number (test only)</label>
        <input type="text" id="card" name="card" required placeholder="4242424242424242" />
      </div>
      <input type="submit" id="place-order" value="Place Order" {submit_disabled} />
    </form>
    """
    return _html_page("Checkout", body, nav)


ORDERS: list[dict] = []


@app.post("/checkout", response_class=HTMLResponse)
async def checkout_submit(
    name: str = Form(...),
    address: str = Form(...),
    card: str = Form(...),
    session: Optional[str] = Cookie(default=None),
):
    user = _get_current_user(session)
    if not user:
        return RedirectResponse("/login", status_code=302)

    items = CART.pop(user, [])
    product_map = {p["id"]: p for p in PRODUCTS}
    total = sum(product_map[pid]["price"] for pid in items if pid in product_map)
    import time
    order_id = f"ORD-{int(time.time())}"
    ORDERS.append({"id": order_id, "user": user, "total": total, "items": items})

    nav = '<a href="/products">Products</a><a href="/logout">Logout</a>'
    body = f"""
    <div class="success" id="order-confirmation">
      Order placed successfully! Order ID: <strong>{order_id}</strong>. Total: ${total:.2f}.
    </div>
    <a href="/products">Continue shopping</a>
    """
    return _html_page("Order Confirmed", body, nav)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
