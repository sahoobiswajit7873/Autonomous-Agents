# Demo App

A tiny FastAPI+HTML application used as the evaluation target for the Test Automation Agent.

## Running

```bash
cd ta-agent
uvicorn demo_app.app:app --port 8080 --reload
```

## Bug Flags

Set the `BUG` environment variable to activate specific bugs:

| Value | Behaviour |
|-------|-----------|
| `wrong_total` | Cart total is off by $1.00 |
| `no_error_banner` | Login error message is hidden on wrong credentials |
| `submit_disabled` | Checkout submit button is always disabled |
| `login_accepts_any_password` | Login accepts any password for valid emails |
| `rename_login_button` | Login button label changed (cosmetic) |
| `move_cart_link` | Cart link removed from products nav (cosmetic) |

Example:
```bash
BUG=wrong_total uvicorn demo_app.app:app --port 8080
```

## Test Credentials
- Email: `user@example.com`
- Password: `password123`
