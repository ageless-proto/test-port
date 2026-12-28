CREATE TABLE plans (code TEXT, name TEXT, price, default_discount);
CREATE TABLE customers (id INTEGER PRIMARY KEY, email, name, phone, country, created, source);
CREATE TABLE subscriptions (id INTEGER PRIMARY KEY, customer_id, plan, price, discount, status, next_bill, cancelled);
CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id, subscription_id, total, status, order_date, charge_ref);
