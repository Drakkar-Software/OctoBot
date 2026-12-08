import { OCTOBOT_WEB_INTERFACE_URL } from "@/lib/external-links"
import { buildMobileUiUrl, MOBILE_UI_TITLE } from "@/lib/mobile-ui"

export type WalletSecretOfficialPasteTarget = {
  label: string
  href: string
}

const OFFICIAL_WEB_INTERFACE_LABEL = "Official OctoBot web interface"

export function walletSecretOfficialPasteTargets(
  apiBase: string | undefined,
  origin: string,
): WalletSecretOfficialPasteTarget[] {
  return [
    {
      label: OFFICIAL_WEB_INTERFACE_LABEL,
      href: OCTOBOT_WEB_INTERFACE_URL,
    },
    {
      label: MOBILE_UI_TITLE,
      href: buildMobileUiUrl(apiBase, origin),
    },
  ]
}