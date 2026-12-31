import { computed, ref } from 'vue'

const isMobileRef = ref(false)
const isCoarseRef = ref(false)
let initialized = false

function initMediaListeners() {
  if (initialized || typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
  initialized = true

  const mqMobile = window.matchMedia('(max-width: 768px)')
  const mqCoarse = window.matchMedia('(pointer: coarse)')

  isMobileRef.value = mqMobile.matches
  isCoarseRef.value = mqCoarse.matches

  const onMobileChange = (e: MediaQueryListEvent) => {
    isMobileRef.value = e.matches
  }
  const onCoarseChange = (e: MediaQueryListEvent) => {
    isCoarseRef.value = e.matches
  }

  if (typeof mqMobile.addEventListener === 'function') {
    mqMobile.addEventListener('change', onMobileChange)
    mqCoarse.addEventListener('change', onCoarseChange)
  } else {
    ;(mqMobile as any).addListener?.(onMobileChange)
    ;(mqCoarse as any).addListener?.(onCoarseChange)
  }
}

export function useMobile() {
  initMediaListeners()

  function drawerWidth(desktopPx: number) {
    return computed<number | string>(() => (isMobileRef.value ? '100%' : desktopPx))
  }

  return {
    isMobile: isMobileRef,
    isCoarsePointer: isCoarseRef,
    drawerWidth,
  }
}
