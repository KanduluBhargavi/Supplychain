# SupplyChain AI

SupplyChain AI is an intelligent retail management and decision support system designed primarily for small grocery and kirana stores. The frontend uses React and Vite; the API uses FastAPI; PostgreSQL is accessed through SQLAlchemy and Psycopg, with Alembic managing schema changes.

## Technology stack

- Frontend: React, Vite, JavaScript, regular CSS
- Backend: Python, FastAPI, Uvicorn
- Database: PostgreSQL, SQLAlchemy 2, Psycopg 3
- Migrations: Alembic

## Folder structure

```text
SupplyChain-AI/
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── styles/
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── index.html
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── database.py
│   │   ├── db_check.py
│   │   ├── main.py
│   │   └── models.py
│   ├── migrations/
│   │   ├── versions/
│   │   └── env.py
│   ├── alembic.ini
│   ├── requirements.txt
│   └── .env.example
├── .gitignore
└── README.md
```

## Database configuration on Windows

Start your PostgreSQL service and create a database named `supplychain_ai`. For example, from a PostgreSQL command prompt with a PostgreSQL role that can create databases:

```powershell
createdb -U postgres supplychain_ai
```

From the project root, create a local environment file:

```powershell
Copy-Item backend\.env.example backend\.env
notepad backend\.env
```

Set `DATABASE_URL` in `backend\.env` to your own PostgreSQL username and password. The example has placeholders only. Keep `backend\.env` private; `.gitignore` excludes it. The URL must use the Psycopg SQLAlchemy driver, for example:

```text
DATABASE_URL=postgresql+psycopg://YOUR_USER:YOUR_PASSWORD@localhost:5432/supplychain_ai
```

If your password contains URL-special characters, percent-encode them in the URL.

## Install backend dependencies and apply migrations

From a PowerShell window at the project root:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
alembic upgrade head
```

The initial migration creates the nine approved tables. Alembic, not application startup, manages database schema changes. To check the applied revision later, run `alembic current` from the `backend` directory.

## Check database connectivity

With `backend\.env` configured and PostgreSQL running:

```powershell
python -m app.db_check
```

Expected output: `Database connection successful.`

## Run the application

Run the backend from the `backend` directory, with its virtual environment active:

```powershell
python -m uvicorn app.main:app --reload --port 8001
```

The API is at `http://127.0.0.1:8001`; its docs are at `/docs`. The frontend uses port 5174 so it can run alongside CivicFlow on port 5173. In a second PowerShell window:

```powershell
cd D:\SupplyChain\frontend
npm install
npm run dev
```

Open `http://localhost:5174`.

The frontend API address can be changed in `frontend/.env.local` using `VITE_API_BASE_URL`. The default is `http://127.0.0.1:8001`; Vite must be restarted after changing the environment file.

## Authentication and product APIs

Set `JWT_SECRET_KEY` in `backend\.env` to a unique random value with at least 32 characters. You can generate one with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`JWT_ACCESS_TOKEN_EXPIRE_MINUTES` defaults to 30. Login uses the email and Argon2 password hash already stored in `users`. The token contains the user ID only; each protected request loads the active user from PostgreSQL and obtains `store_id` and `role` from that row. Product database queries always filter by this authenticated store. Product creation, changes, and deactivation require the `owner` or `manager` role; authenticated users can view products.

### Create the first owner account

Run the bootstrap once from the `backend` directory after PostgreSQL is running and `backend\.env` is configured:

```powershell
cd D:\SupplyChain\backend
.\.venv\Scripts\python.exe -m app.create_initial_owner
```

The script asks for the store name, owner name, email, and hidden password (twice for confirmation). It hashes the password with the same Argon2 helper used by authentication. It refuses to run if any owner already exists, and it uses a transaction-scoped PostgreSQL advisory lock plus a second owner check to handle simultaneous runs. The store and owner are committed atomically. The password is never printed or logged.

Verify the account using `psql` or pgAdmin without selecting the password hash:

```sql
SELECT s.name AS store_name, u.full_name, u.email, u.role, u.is_active
FROM users AS u
JOIN stores AS s ON s.id = u.store_id
WHERE u.role = 'owner';
```

Available endpoints:

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/auth/login` | Verify email/password and return a bearer token plus user ID, store ID, and role |
| `GET` | `/auth/me` | Return ID, store ID, and role for the token’s active user |
| `POST` | `/products` | Add a product (starts with zero stock) |
| `POST` | `/products/import` | Import products from a CSV or `.xlsx` catalogue (owner/manager only; imported stock is zero) |
| `GET` | `/products` | List active products; supports `search`, `category`, `include_inactive`, `limit`, and `offset` |
| `GET` | `/products/{product_id}` | View one product in the current user’s store |
| `PATCH` | `/products/{product_id}` | Update editable product details |
| `DELETE` | `/products/{product_id}` | Deactivate a product; does not delete its row |
| `POST` | `/transactions/checkout` | Complete a POS sale, reduce stock, and record sale movements (owner/manager/cashier) |
| `POST` | `/inventory/receipts` | Record a received supplier purchase and increase stock (owner/manager) |
| `POST` | `/inventory/adjustments` | Record a reasoned signed stock adjustment (owner/manager) |
| `GET` | `/inventory/stock` | View store product balances (all authenticated users) |
| `GET` | `/inventory/low-stock` | View active products at or below reorder level (all authenticated users) |
| `GET` | `/inventory/movements` | View paginated stock movement history (owner/manager) |

PowerShell login example:

```powershell
$login = Invoke-RestMethod `
  -Uri http://127.0.0.1:8001/auth/login `
  -Method Post `
  -ContentType "application/json" `
  -Body (@{ email = "owner@example.com"; password = "YOUR_PASSWORD" } | ConvertTo-Json)
$token = $login.access_token
$headers = @{ Authorization = "Bearer $token" }
```

List/search and filter products:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8001/products?search=rice&category=Grains" -Headers $headers
Invoke-RestMethod -Uri "http://127.0.0.1:8001/auth/me" -Headers $headers
```

Add and edit a product:

```powershell
$newProduct = @{
  name = "Basmati Rice"
  sku = "RICE-001"
  category = "Grains"
  unit = "kg"
  selling_price = 120.00
  cost_price = 95.00
  reorder_level = 5.000
} | ConvertTo-Json
$product = Invoke-RestMethod -Uri http://127.0.0.1:8001/products -Method Post -ContentType "application/json" -Headers $headers -Body $newProduct

$update = @{ selling_price = 125.00 } | ConvertTo-Json
Invoke-RestMethod -Uri "http://127.0.0.1:8001/products/$($product.id)" -Method Patch -ContentType "application/json" -Headers $headers -Body $update
```

Deactivate (soft-delete) a product:

```powershell
Invoke-WebRequest -Uri "http://127.0.0.1:8001/products/$($product.id)" -Method Delete -Headers $headers
```

Product create/update requests do not accept `store_id` or `current_stock`. The server assigns the store from the authenticated user; stock remains read-only here so later inventory movements can maintain the authoritative ledger and balance together.

### POS checkout

Checkout uses product IDs and decimal quantities; selling prices come from the product records in the authenticated user's store. Each product can appear only once per request. The optional overall discount cannot exceed the subtotal. Payment method must be `Cash`, `UPI`, or `Card`. Checkout records a completed transaction, item price snapshots, stock reductions, and linked negative `sale` inventory movements atomically. Tax is currently recorded as zero.

### Inventory management

Owners and managers can record stock receipts and manual adjustments. A receipt creates a received purchase record, item cost snapshots, stock increases and linked `purchase` inventory movements atomically. Supplier IDs are checked against the authenticated store. An optional supplier invoice number cannot be recorded twice for the same store and supplier.

Adjustments require a signed, nonzero quantity and a reason. The authenticated user and timestamp are stored in the inventory movement. Both receipt and adjustment operations lock product rows and reject any result that would make stock negative. Cashiers can view `/inventory/stock` and `/inventory/low-stock`, but cannot receive stock, adjust it, or view the movement history.

```powershell
$checkout = @{
  items = @(
    @{ product_id = 1; quantity = "1.500" },
    @{ product_id = 2; quantity = "2" }
  )
  discount_amount = "5.00"
  payment_method = "UPI"
} | ConvertTo-Json -Depth 4

Invoke-RestMethod `
  -Uri http://127.0.0.1:8001/transactions/checkout `
  -Method Post `
  -ContentType "application/json" `
  -Headers $headers `
  -Body $checkout
```

### Import a product catalogue

Only an authenticated owner or manager can import products. Upload a `.csv` or `.xlsx` file to `POST /products/import` as multipart form data using the field name `file`. The required header columns are `product_name`, `unit`, and `selling_price`. Optional columns are `SKU`, `barcode`, `category`, `cost_price`, and `reorder_level`. Header matching ignores case and surrounding spaces. Imported products always start with `current_stock = 0`; any `store_id` column is ignored because the API takes the store from the authenticated user.

Example CSV:

```csv
product_name,SKU,barcode,category,unit,selling_price,cost_price,reorder_level
Basmati Rice,RICE001,8901234567890,Groceries,kg,125.00,95.00,10
```

The response reports the number of non-empty data rows, inserted rows, skipped rows, and row-specific errors. Duplicate SKUs and barcodes are checked within the upload and against products in the authenticated user's store. Bad rows are skipped while valid rows can be inserted. If the database cannot commit the batch, the transaction rolls back and the API returns an error rather than reporting rows as inserted.

PowerShell example (after obtaining `$headers` with the login example above):

```powershell
Invoke-RestMethod `
  -Uri http://127.0.0.1:8001/products/import `
  -Method Post `
  -Headers $headers `
  -Form @{ file = Get-Item .\products.csv }
```

## Verify tables in PostgreSQL

In PowerShell:

```powershell
psql -U YOUR_USER -d supplychain_ai -c "\dt"
```

The output should list `stores`, `users`, `products`, `transactions`, `transaction_items`, `inventory_movements`, `suppliers`, `purchase_records`, `purchase_items`, and Alembic's `alembic_version` migration tracking table.

To inspect the migration history:

```powershell
cd D:\SupplyChain\backend
alembic history
alembic current
```

## Database architecture files

- `backend/app/models.py` defines the nine SQLAlchemy models, relationships, tenant-scoped composite foreign keys, indexes, and checks.
- `backend/app/database.py` loads `DATABASE_URL`, creates a pooled SQLAlchemy engine with connection health checks, and provides a session dependency for later API routes.
- `backend/app/db_check.py` runs a simple `SELECT 1` connectivity check.
- `backend/alembic.ini`, `backend/migrations/env.py`, and `backend/migrations/versions/` configure Alembic and hold schema migrations.
- `backend/.env.example` documents local settings without containing credentials.

The migration creates the data model only. The API currently includes authentication and product catalogue operations; billing and inventory APIs are planned for later chunks.
