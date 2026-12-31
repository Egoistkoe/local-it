import { reactive } from 'vue'

export interface ScanOptions {
  title?: string
  placeholder?: string
  hint?: string
}

interface ScannerState {
  open: boolean
  title: string
  placeholder: string
  hint: string
}

export const scannerState = reactive<ScannerState>({
  open: false,
  title: '扫码查资产 / 录入编号',
  placeholder: '扫入或输入固资号 / SN 序列号...',
  hint: '',
})

let activeResolver: ((code: string | null) => void) | null = null

/**
 * Attempt native Capacitor MLKit / BarcodeScanner plugin when packaged as APK/IPA.
 * Returns null if not running in native shell or plugin not installed.
 */
async function tryNativeCapacitorScan(): Promise<string | null> {
  try {
    const plugins = (window as any)?.Capacitor?.Plugins
    if (!plugins) return null

    // @capacitor-mlkit/barcode-scanning
    if (plugins.BarcodeScanner?.scan) {
      const res = await plugins.BarcodeScanner.scan()
      const raw = res?.barcodes?.[0]?.rawValue || res?.content || ''
      return raw ? String(raw).trim() : null
    }
    // @capacitor-community/barcode-scanner / generic scan plugin
    if (plugins.BarcodeScanner?.startScan) {
      const res = await plugins.BarcodeScanner.startScan()
      const raw = res?.content || ''
      return raw ? String(raw).trim() : null
    }
  } catch {
    // Fall back gracefully to built-in scan sheet
  }
  return null
}

export function resolveScan(code: string | null) {
  scannerState.open = false
  const fn = activeResolver
  activeResolver = null
  if (fn) fn(code ? code.trim() : null)
}

export async function requestScan(opts: ScanOptions = {}): Promise<string | null> {
  const nativeHit = await tryNativeCapacitorScan()
  if (nativeHit) return nativeHit

  // Cancel any stale unresolved request
  if (activeResolver) {
    activeResolver(null)
    activeResolver = null
  }

  scannerState.title = opts.title || '扫码查资产 / 录入编号'
  scannerState.placeholder = opts.placeholder || '扫入或输入固资号 / SN 序列号...'
  scannerState.hint = opts.hint || ''
  scannerState.open = true

  return new Promise<string | null>((resolve) => {
    activeResolver = resolve
  })
}

export function useScanner() {
  return {
    scannerState,
    requestScan,
    resolveScan,
  }
}
