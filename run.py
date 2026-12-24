# Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
# All rights reserved for the author's original contributions to MOHA.
# Third-party libraries and components remain subject to their respective licenses.
# Authorship/ownership claims must match the actual human contributions and agreements.

import os
from dotenv import load_dotenv
load_dotenv()
from backend.app import app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port, debug=False)
