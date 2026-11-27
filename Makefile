.PHONY: help test report demo view serve clean

help:
	@echo "make test    运行全部 unittest"
	@echo "make report  生成当前场景 JSON+Markdown 交验记录"
	@echo "make demo    生成 reports/ 与 states/ 全套示例（含 HTTP 暂停/恢复自检）"
	@echo "make view    启动本地复核网页 http://127.0.0.1:8770"
	@echo "make serve   启动协议回放台 http://127.0.0.1:8765"

test:
	python3 -m unittest discover -s tests -v

report:
	python3 analyze.py report --summary \
	  --out reports/TR-current.json --markdown reports/TR-current.md

demo:
	python3 analyze.py demo

view:
	python3 analyze.py view --port 8770 \
	  --compare reports/TR-v1-upto14.json reports/TR-current.json \
	  --state states/desk-resumed-full.json

serve:
	python3 bench.py --listen 8765

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
