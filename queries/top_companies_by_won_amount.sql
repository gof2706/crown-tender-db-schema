-- Топ-3 компании по сумме выигранных тендеров (контрактов) за последний месяц.
--
-- "Выигранный тендер" интерпретируется как контракт (запись в contractors),
-- подписанный за последние 30 дней от текущей даты.

SELECT
    c.id                                AS company_id,
    c.name                              AS company_name,
    COUNT(ct.id)                        AS contracts_won,
    SUM(ct.contract_amount)             AS total_amount
FROM contractors ct
JOIN companies c ON c.id = ct.company_id
WHERE ct.contract_signed_at >= (CURRENT_DATE - INTERVAL '30 days')
GROUP BY c.id, c.name
ORDER BY total_amount DESC
LIMIT 3;
