"""Keep import errors visible when Windows launches the app without a console."""
import ctypes
import sys
import traceback
try:
    from glassshot import main
    sys.exit(main())
except Exception:
    ctypes.windll.user32.MessageBoxW(None,traceback.format_exc(),'流光长截图启动失败',0x10)
