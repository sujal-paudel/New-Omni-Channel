import { useAuth } from "@/contexts/auth-context";

export function usePermissions() {
  const { user } = useAuth();
  const isSuperAdmin = user?.role === "super_admin" || user?.role === "owner";
  const isMerchantAdmin = user?.role === "manager" || user?.role === "admin";

  return {
    isSuperAdmin,
    isMerchantAdmin,
    canViewCompanies: Boolean(user),
    canManageCompanies: isSuperAdmin,
    canManageWorkspace: isSuperAdmin,
    canManageIntegrations: isSuperAdmin,
    canManageTeam: isSuperAdmin || isMerchantAdmin,
    canInviteTeam: isSuperAdmin || isMerchantAdmin,
  };
}
