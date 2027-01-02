"""Console worker entrypoint for the native host; stdout is framed RPC only."""
from shiftme.webview_bridge import main

if __name__=="__main__":
    raise SystemExit(main())
