#!/usr/bin/env zsh
# Re-render the HowTo's slide diagram from its Mermaid source.
# Usage: zsh docs/diagrams/render.zsh      (run from anywhere)
# Needs node and a Chrome/Chromium. Override the browser with CHROME_PATH.
set -eu
here=${0:A:h}
chrome=${CHROME_PATH:-/usr/bin/google-chrome}
# Mermaid render, then composed into a 16:9 slide with title and legend.
# Scale 4 gives the width the 16:9 slide needs.
raw=$(mktemp --suffix=.png)
cfg2=$(mktemp --suffix=.json)
print -r -- '{"theme":"base","themeVariables":{"fontSize":"26px","fontFamily":"DejaVu Sans, Arial"},"flowchart":{"nodeSpacing":40,"rankSpacing":60,"padding":16}}' > $cfg2
cfgp=$(mktemp --suffix=.json)
print -r -- "{\"executablePath\":\"$chrome\",\"args\":[\"--no-sandbox\"]}" > $cfgp
PUPPETEER_SKIP_DOWNLOAD=1 npx --yes @mermaid-js/mermaid-cli \
  -p $cfgp \
  -c $cfg2 \
  -i $here/fan-out-slide.mmd \
  -o $raw \
  -s 4 \
  -b white
python3 -I $here/make_slide.py $raw $here/../../images/09-fan-out-slide.png
rm -f $raw $cfg2 $cfgp
print "wrote slide image"
