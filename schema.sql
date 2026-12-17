PRAGMA foreign_keys = ON;

-- One sale line per SKU per order. Units are positive integers.
CREATE TABLE sales (
    order_id TEXT NOT NULL,
    sku TEXT NOT NULL,
    ordered_on TEXT NOT NULL,
    units INTEGER NOT NULL CHECK (units > 0),
    PRIMARY KEY (order_id, sku)
);

CREATE TABLE return_events (
    event_id TEXT PRIMARY KEY NOT NULL,
    order_id TEXT NOT NULL,
    sku TEXT NOT NULL,
    returned_on TEXT NOT NULL,
    units INTEGER NOT NULL CHECK (units > 0),
    FOREIGN KEY (order_id, sku) REFERENCES sales (order_id, sku)
);
