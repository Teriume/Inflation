CREATE VIEW validation AS
SELECT m.month, m.key_rate, o.key_rate AS official_rate,
       m.inflation_yoy, o.inflation_yoy AS official_yoy,
       abs(m.inflation_yoy - o.inflation_yoy) AS abs_error_pp,
       m.inflation_yoy - o.inflation_yoy AS inflation_diff_pp,
       m.key_rate - o.key_rate AS rate_diff_pp
FROM monthly m LEFT JOIN official o USING (month);

CREATE VIEW annual AS
SELECT substr(month, 1, 4) AS year, count(*) AS months,
       avg(key_rate) AS mean_month_end_rate,
       avg(inflation_yoy) AS mean_inflation_yoy,
       max(CASE WHEN substr(month, 6, 2) = '12' THEN inflation_yoy END) AS december_yoy,
       sum(CASE WHEN rate_change_pp > 0 THEN 1 ELSE 0 END) AS hikes,
       sum(CASE WHEN rate_change_pp < 0 THEN 1 ELSE 0 END) AS cuts,
       sum(CASE WHEN rate_change_pp = 0 THEN 1 ELSE 0 END) AS unchanged
FROM monthly GROUP BY year;

-- Коэффициент Пирсона между ставкой в t и инфляцией в t + h.
CREATE VIEW lag_correlations AS
WITH RECURSIVE lags(h) AS (
    VALUES (0) UNION ALL SELECT h + 1 FROM lags WHERE h < 24
), pairs AS (
    SELECT h, a.key_rate AS x, b.inflation_yoy AS y
    FROM lags CROSS JOIN monthly a
    JOIN monthly b ON b.month = date(a.month, '+' || h || ' months')
), centered AS (
    SELECT h, x - avg(x) OVER w AS dx, y - avg(y) OVER w AS dy
    FROM pairs WINDOW w AS (PARTITION BY h)
)
SELECT h AS lag_months, count(*) AS pairs,
       sum(dx * dy) / nullif(sqrt(sum(dx * dx) * sum(dy * dy)), 0) AS correlation
FROM centered GROUP BY h;

CREATE VIEW metrics AS
WITH errors AS (
    SELECT sample, target, horizon, model, prediction - actual AS error
    FROM backtest
)
SELECT sample, target, horizon, model, count(*) AS observations,
       avg(abs(error)) AS mae, sqrt(avg(error * error)) AS rmse,
       avg(error) AS bias
FROM errors GROUP BY sample, target, horizon, model;
