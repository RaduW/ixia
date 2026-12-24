-- @database smarty
-- Each claim with its policy.
select c.claim_number, c.status, c.estimated_amount,
       p.policy_number, p.product
from claims.claims c
join claims.policies p on p.id = c.policy_id
order by c.created_at desc
limit 50
