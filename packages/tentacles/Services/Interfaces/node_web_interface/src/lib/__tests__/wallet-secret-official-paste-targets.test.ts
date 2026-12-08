import { describe, expect, it } from "vitest"

import { OCTOBOT_WEB_INTERFACE_URL } from "@/lib/external-links"
import { MOBILE_UI_TITLE } from "@/lib/mobile-ui"
import { walletSecretOfficialPasteTargets } from "@/lib/wallet-secret-official-paste-targets"

describe("walletSecretOfficialPasteTargets", () => {
  it("returns hosted URL and origin /mobile/ when apiBase is empty", () => {
    const targets = walletSecretOfficialPasteTargets(
      "",
      "http://192.168.0.10:5001",
    )
    expect(targets).toHaveLength(2)
    expect(targets[0]).toEqual({
      label: "Official OctoBot web interface",
      href: OCTOBOT_WEB_INTERFACE_URL,
    })
    expect(targets[1]).toEqual({
      label: MOBILE_UI_TITLE,
      href: "http://192.168.0.10:5001/mobile/",
    })
  })

  it("uses apiBase for /mobile/ when set", () => {
    const targets = walletSecretOfficialPasteTargets(
      "http://localhost:8000",
      "http://localhost:5173",
    )
    expect(targets[1].href).toBe("http://localhost:8000/mobile/")
    expect(targets[1].href).not.toContain("5173")
  })

  it("uses locked labels", () => {
    const targets = walletSecretOfficialPasteTargets(undefined, "http://node")
    expect(targets[0].label).toBe("Official OctoBot web interface")
    expect(targets[1].label).toBe(MOBILE_UI_TITLE)
  })
})