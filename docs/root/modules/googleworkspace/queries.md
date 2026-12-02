# Query organizational unit membership

To list Google Workspace accounts by organizational unit (OU), use the
`IN_ORG_UNIT` relationship. The optional match includes OUs that have no
accounts. Each account appears under its assigned OU, not under its ancestors.

```cypher
MATCH (:GoogleWorkspaceTenant {id: $customer_id})-[:RESOURCE]->(ou:GoogleWorkspaceOrgUnit)
OPTIONAL MATCH (user:GoogleWorkspaceUser)-[:IN_ORG_UNIT]->(ou)
RETURN ou.org_unit_path AS org_unit, collect(user.primary_email) AS accounts
ORDER BY org_unit
```

If you haven't enabled OU sync, you can still read the assigned path from
`GoogleWorkspaceUser.org_unit_path`. That property doesn't tell you which OUs
have no accounts.
