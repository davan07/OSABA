CC := gcc
CFLAGS := -O2 -Wall -Wextra

all: c/bin/printer_starvation c/bin/printer_aging

c/bin/printer_starvation: c/printer_starvation.c
	@mkdir -p c/bin
	$(CC) $(CFLAGS) $< -o $@

c/bin/printer_aging: c/printer_aging.c
	@mkdir -p c/bin
	$(CC) $(CFLAGS) $< -o $@

run: all
	python3 backend/server.py --port 8000

clean:
	rm -rf c/bin

.PHONY: all run clean
