"""Dispatch draft and gameplay; a failed turn is logged and still yields."""

import traceback

import cambc
import draft
from bot import Bot


def main():
    bot = Bot()
    while True:
        try:
            if cambc.is_draft():
                draft.play()
            else:
                bot.play_turn()
        except Exception as error:
            # The first line keeps the old "bot error: ..." form; the traceback after it says where it happened.
            print(f"bot error: {error}\n{traceback.format_exc().rstrip()}", flush=True)

        cambc.end_turn()


if __name__ == "__main__":
    main()
