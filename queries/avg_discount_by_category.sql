-- Средняя экономия (%) от стартовой цены лота по категориям за последние 3 месяца.
--
-- Экономия считается как (starting_price - contract_amount) / starting_price.
-- NULLIF защищает от деления на ноль, если стартовая цена лота была указана как 0.
-- Показывает только категории минимум с 2 закрытыми контрактами за период,
-- чтобы не выводить статистику по единичным случайным сделкам.

SELECT
    l.category,
    COUNT(*)                                                              AS contracts_count,
    ROUND(AVG(
        (l.starting_price - ct.contract_amount) / NULLIF(l.starting_price, 0) * 100
    ), 2)                                                                  AS avg_discount_percent
FROM contractors ct
JOIN lots l ON l.id = ct.lot_id
WHERE ct.contract_signed_at >= (CURRENT_DATE - INTERVAL '3 months')
GROUP BY l.category
HAVING COUNT(*) >= 2
ORDER BY avg_discount_percent DESC;
