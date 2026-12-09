"""Pure ownership policy, independently testable."""
PUBLIC_TENANT_ID = "00000000-0000-0000-0000-000000000001"
PUBLIC_TENANTS = {None, PUBLIC_TENANT_ID}
def guest_repo_allowed(tenant_id,canonical_url):
    return tenant_id in PUBLIC_TENANTS and canonical_url.startswith('https://github.com/')
def owned(tenant_id,user_tenant):
    return tenant_id not in PUBLIC_TENANTS and tenant_id==user_tenant
