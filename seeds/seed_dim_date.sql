-- seeds/seed_dim_date.sql — календарь 2024–2028.
-- academic_year перекатывается 1 сентября: с сентября — текущий→следующий год,
-- иначе прошлый→текущий.
-- Идемпотентно: PK date_day → ON CONFLICT DO NOTHING.
INSERT INTO core.dim_date (date_day, year, quarter, month, day, week, weekday, is_weekend, academic_year)
SELECT d::date,
       extract(year    from d)::smallint,
       extract(quarter from d)::smallint,
       extract(month   from d)::smallint,
       extract(day     from d)::smallint,
       extract(week    from d)::smallint,
       extract(isodow  from d)::smallint,
       extract(isodow  from d) >= 6,
       CASE WHEN extract(month from d) >= 9
            THEN extract(year from d)     || '-' || (extract(year from d) + 1)
            ELSE (extract(year from d)-1) || '-' ||  extract(year from d) END
FROM generate_series('2024-01-01'::date, '2028-12-31'::date, interval '1 day') AS d
ON CONFLICT (date_day) DO NOTHING;
