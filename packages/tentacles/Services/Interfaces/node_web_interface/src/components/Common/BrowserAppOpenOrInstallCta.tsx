import { Button } from "@/components/ui/button"
import useAuth from "@/hooks/useAuth"
import { useMobileUi } from "@/hooks/useMobileUi"
import {
  getMobileUiView,
  isMobileUiDownloadBusy,
  mobileUiErrorMessage,
} from "@/lib/mobile-ui"

const DEFAULT_READY_LABEL = "Open browser app"

export type BrowserAppOpenOrInstallCtaProps = {
  openHref: string
  readyLabel?: string
}

export function BrowserAppOpenOrInstallCta({
  openHref,
  readyLabel = DEFAULT_READY_LABEL,
}: BrowserAppOpenOrInstallCtaProps) {
  const { user } = useAuth()
  const {
    install,
    isInstallRequestPending,
    installRequestFailed,
    isLoading,
    status,
  } = useMobileUi()
  const isAdmin = user?.is_superuser === true
  const view = getMobileUiView(status, isAdmin)

  if (isLoading) {
    return (
      <Button type="button" size="sm" disabled aria-busy="true">
        {readyLabel}
      </Button>
    )
  }

  if (view.kind === "hidden") {
    return null
  }

  const installFailedMessage = installRequestFailed
    ? mobileUiErrorMessage("install_failed")
    : null

  if (isMobileUiDownloadBusy(view, isInstallRequestPending)) {
    return (
      <div className="flex flex-col items-start gap-2">
        <Button type="button" size="sm" disabled>
          Downloading...
        </Button>
        <p className="text-xs text-muted-foreground">
          This can take a minute.
        </p>
      </div>
    )
  }

  if (view.kind === "install") {
    const errorMessage = view.error ?? installFailedMessage
    return (
      <div className="flex flex-col items-start gap-2">
        <Button type="button" size="sm" onClick={install}>
          Download
        </Button>
        {errorMessage ? (
          <p className="text-sm text-destructive">{errorMessage}</p>
        ) : null}
      </div>
    )
  }

  if (view.kind === "ready") {
    const errorMessage = view.error ?? installFailedMessage
    return (
      <div className="flex flex-col items-start gap-2">
        <Button type="button" size="sm" asChild>
          <a href={openHref} target="_blank" rel="noopener noreferrer">
            {readyLabel}
          </a>
        </Button>
        {errorMessage ? (
          <p className="text-sm text-destructive">{errorMessage}</p>
        ) : null}
      </div>
    )
  }

  return null
}