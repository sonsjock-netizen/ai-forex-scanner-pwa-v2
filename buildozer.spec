[app]

title = AI Forex Trading Scanner
package.name = aiforexscanner
package.domain = org.sonsjock

source.dir = .
source.include_exts = py,html,txt

version = 1.0.0

requirements = python3,requests==2.32.3,numpy

orientation = portrait
fullscreen = 0

android.permissions = INTERNET
android.archs = arm64-v8a
android.minapi = 24
android.api = 35
android.skip_update = True
p4a.branch = develop
android.sdk_path = /usr/local/lib/android/sdk


p4a.bootstrap = webview
p4a.port = 5000

[buildozer]

log_level = 2
warn_on_root = 1

