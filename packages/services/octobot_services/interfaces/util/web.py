#  Drakkar-Software OctoBot-Services
#  Copyright (c) Drakkar-Software, All rights reserved.
#
#  This library is free software; you can redistribute it and/or
#  modify it under the terms of the GNU Lesser General Public
#  License as published by the Free Software Foundation; either
#  version 3.0 of the License, or (at your option) any later version.
#
#  This library is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
#  Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public
#  License along with this library.

import os
import threading
import webbrowser

import octobot_commons.logging as octobot_commons_logging


def open_in_background_browser(url):
    """
    Uses webbrowser.open(url) but skips non-background browsers as they are blocking the current process,
    we don't want that.
    Warning: should be called before any other call to webbrowser otherwise default browser discovery
    (including non-background browsers) will be processed by webbrowser
    """
    # env var used to identify console browsers, which are not background browsers
    term_var = "TERM"
    prev_val = None
    if term_var in os.environ:
        prev_val = os.environ[term_var]
        # unsetting it skips console browser discovery
        os.environ[term_var] = ""
    try:
        webbrowser.open(url)
    finally:
        if prev_val is not None:
            # restore env variable
            os.environ[term_var] = prev_val


def schedule_open_in_background_browser(
    url: str, logger: octobot_commons_logging.BotLogger
) -> None:
    """
    Open url in a daemon thread so the caller (e.g. uvicorn serve path) is never blocked.

    Sync webbrowser.open can block the calling thread for a long time on Windows when a
    non-background browser handler is chosen; call this from interface startup instead of
    open_in_background_browser on the server thread.
    """
    def open_task() -> None:
        try:
            open_in_background_browser(url)
            logger.info("Scheduled browser open completed for %s", url)
        except Exception as err:
            logger.exception(
                err,
                True,
                f"Impossible to open automatically in browser: {err} ({err.__class__.__name__})",
            )

    logger.info(
        "Scheduling browser open at %s",
        url,
    )
    thread = threading.Thread(
        target=open_task,
        name="OpenInBackgroundBrowser",
        daemon=True,
    )
    thread.start()
