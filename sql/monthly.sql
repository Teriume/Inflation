-- Для индекса 100,81 рост за месяц равен 0,81%. Индексы перемножаются.
CREATE TABLE prices AS
SELECT month, category, price_index,
       price_index - 100 AS inflation_mom,
       CASE WHEN count(*) OVER year_window = 12
            THEN 100 * (exp(sum(ln(price_index / 100.0)) OVER year_window) - 1)
       END AS inflation_yoy,
       100 * (exp(sum(ln(price_index / 100.0)) OVER since_january) - 1) AS inflation_ytd
FROM cpi
WINDOW year_window AS (
           PARTITION BY category ORDER BY month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW
       ),
       since_january AS (
           PARTITION BY category, substr(month, 1, 4) ORDER BY month
       );

CREATE UNIQUE INDEX prices_month ON prices(month, category);

-- У последнего дня месяца может не быть записи, например в выходной.
CREATE VIEW month_end_rates AS
WITH ranked AS (
    SELECT date(day, 'start of month') AS month, day, rate,
           row_number() OVER (PARTITION BY substr(day, 1, 7) ORDER BY day DESC) AS position
    FROM rates
)
SELECT month, day AS rate_date, rate AS key_rate
FROM ranked WHERE position = 1;

CREATE TABLE monthly AS
WITH combined AS (
    SELECT p.month, p.inflation_mom, p.inflation_yoy, p.inflation_ytd,
           f.inflation_yoy AS food_yoy, n.inflation_yoy AS nonfood_yoy,
           s.inflation_yoy AS services_yoy, r.rate_date, r.key_rate
    FROM prices p
    JOIN prices f ON f.month = p.month AND f.category = 'food'
    JOIN prices n ON n.month = p.month AND n.category = 'nonfood'
    JOIN prices s ON s.month = p.month AND s.category = 'services'
    JOIN month_end_rates r ON r.month = p.month
    WHERE p.category = 'all' AND p.inflation_yoy IS NOT NULL
)
SELECT *,
       key_rate - lag(key_rate) OVER w AS rate_change_pp,
       inflation_yoy - lag(inflation_yoy) OVER w AS inflation_change_pp,
       key_rate - inflation_yoy AS spread_pp,
       100 * ((100 + key_rate) / (100 + inflation_yoy) - 1) AS real_rate_proxy
FROM combined
WINDOW w AS (ORDER BY month)
ORDER BY month;

CREATE UNIQUE INDEX monthly_month ON monthly(month);
