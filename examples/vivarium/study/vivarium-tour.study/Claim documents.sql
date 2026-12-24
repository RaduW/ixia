-- @bucket docs = mock-smarty/claim-documents
-- The bucket's listing as a table: <claim>/<document id>/<file name>
select split_part(key, '/', 1) as claim,
       split_part(key, '/', 3) as file,
       size, last_modified
from docs
where key like 'CL-%'
order by last_modified desc
limit 50
