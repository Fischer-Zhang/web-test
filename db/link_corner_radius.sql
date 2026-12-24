-- 把「R角大小」連到管理項目：「偶正形類」「長方形類」底下的 R角項目已經標成要管理
-- 預設值，資料也已經在 corner_radius，只差 prop_item_links 沒有對應，所以一直顯示
-- 「未建置」。執行後，管理項目頁（網頁與 Excel 都是）會改成「已建置」，點得進去。
--
-- 為什麼不是網頁自己做：prop_item_links 是資料庫管理者維護的設定，網站帳號只有讀取
-- 權限（見 db/business-rules.md §11）。請用 root 或有寫入權限的帳號執行一次。
--
-- 用法（Windows 請用 cmd，PowerShell 不支援 <）：
--   mysql --default-character-set=utf8mb4 -uroot -p param_store_demo < db\link_corner_radius.sql
--
-- * 可以重複執行：已經連好的項目不會再多一筆。
-- * 依名稱往上找兩層（R角… → 尺寸 → 形狀），不寫死任何代碼。
-- * 不同資料表的文字相比時都指定了 COLLATE：各表建立的時間不同，排序規則不一定相同，
--   不指定的話 MySQL 可能直接報 Illegal mix of collations。
-- * 重跑 db/demo_setup.sql 會用正式資料重建 demo，之後要再執行一次這支。
--
-- 還原（只刪這支加的那幾筆）：
--   DELETE FROM prop_item_links
--   WHERE source_table = 'corner_radius' AND filter_sql LIKE 'is\_active = 1 AND shape = %';
SET NAMES utf8mb4;

START TRANSACTION;

-- Excel 用 module_code 找頁面名稱與按鈕巨集；從現有設定查，查不到才用預設名稱。
SET @module := COALESCE(
  (SELECT m.module_code
     FROM console_grids g
     JOIN console_modules m ON m.sheet_name = g.sheet_name COLLATE utf8mb4_0900_ai_ci AND m.is_active = 1
    WHERE g.table_name = 'corner_radius' AND g.is_active = 1
    ORDER BY m.sort_order
    LIMIT 1),
  'corner_radius');

INSERT INTO prop_item_links (item_code, module_code, source_table, filter_sql, sort_order)
SELECT item.item_code, @module, 'corner_radius', CONCAT('is_active = 1 AND shape = ''', shape.item_name, ''''), 10
  FROM prop_items item
  JOIN prop_items size  ON size.item_code  = item.parent_code
  JOIN prop_items shape ON shape.item_code = size.parent_code
 WHERE item.item_name LIKE 'R角%'
   AND item.manage_default = '是'
   AND item.is_active = 1
   AND shape.item_name IN ('偶正形類', '長方形類')
   AND NOT EXISTS (SELECT 1 FROM prop_item_links l
                    WHERE l.item_code = item.item_code COLLATE utf8mb4_0900_ai_ci
                      AND l.source_table = 'corner_radius');

COMMIT;

-- 結果：應該列出偶正形類、長方形類各一筆；啟用筆數是 0 的話，請先到「R角大小」補資料。
SELECT l.item_code  AS `代碼`,
       shape.item_name AS `形狀`,
       item.item_name  AS `項目`,
       l.module_code   AS `頁面`,
       (SELECT COUNT(*) FROM corner_radius c
         WHERE c.is_active = 1 AND c.shape = shape.item_name COLLATE utf8mb4_0900_ai_ci) AS `啟用筆數`
  FROM prop_item_links l
  JOIN prop_items item  ON item.item_code  = l.item_code COLLATE utf8mb4_0900_ai_ci
  JOIN prop_items size  ON size.item_code  = item.parent_code
  JOIN prop_items shape ON shape.item_code = size.parent_code
 WHERE l.source_table = 'corner_radius'
 ORDER BY l.item_code;
