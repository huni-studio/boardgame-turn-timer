#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
npx cap add android 로 생성된 android/app/build.gradle 에 릴리스 서명 설정을 주입합니다.
(android/key.properties 는 workflow가 미리 생성)

선택 환경변수
  VERSION_CODE  정수 (예: 1, 2, 3 ...) → versionCode 교체
  VERSION_NAME  문자열 (예: 1.0.0)     → versionName 교체
"""
import os
import pathlib
import re
import sys

GRADLE = pathlib.Path("android/app/build.gradle")


def main():
    if not GRADLE.exists():
        print("ERROR: android/app/build.gradle 이 없습니다. 먼저 'npx cap add android'를 실행하세요.")
        sys.exit(1)

    s = GRADLE.read_text(encoding="utf-8")

    if "keystoreProperties" not in s:
        # 1) android { } 앞에 key.properties 로더 + signingConfigs 삽입
        loader = (
            'def keystorePropertiesFile = rootProject.file("key.properties")\n'
            'def keystoreProperties = new Properties()\n'
            'if (keystorePropertiesFile.exists()) {\n'
            '    keystoreProperties.load(new FileInputStream(keystorePropertiesFile))\n'
            '}\n\n'
            'android {\n'
            '    signingConfigs {\n'
            '        release {\n'
            "            storeFile file(keystoreProperties['storeFile'])\n"
            "            storePassword keystoreProperties['storePassword']\n"
            "            keyAlias keystoreProperties['keyAlias']\n"
            "            keyPassword keystoreProperties['keyPassword']\n"
            "            storeType keystoreProperties['storeType']\n"
            '        }\n'
            '    }\n'
        )
        if "android {" not in s:
            print("ERROR: build.gradle 에서 'android {' 블록을 찾지 못했습니다.")
            sys.exit(1)
        s = s.replace("android {", loader, 1)

        # 2) buildTypes 안의 release { } 첫 줄에 signingConfig 추가
        m = re.search(r"buildTypes\s*\{", s)
        if not m:
            print("ERROR: buildTypes 블록을 찾지 못했습니다.")
            sys.exit(1)
        rel = s.find("release {", m.end())
        if rel == -1:
            # 흔한 변형: release {\n ... } 이 아닌 경우 buildTypes 블록 끝에 추가
            close = s.find("\n    }", m.end())
            s = s[:close] + '\n            signingConfig signingConfigs.release' + s[close:]
        else:
            nl = s.find("\n", rel)
            indent = "            "
            line_start = s.rfind("\n", 0, rel) + 1
            existing = s[line_start:rel]
            indent = "            "
            if existing.strip() == "":
                indent = existing + "    "  # release { 보다 한 단계 안쪽
            s = s[:nl + 1] + indent + "signingConfig signingConfigs.release\n" + s[nl + 1:]
        print("patched: signingConfig 추가")
    else:
        print("skip: 이미 서명 패치됨")

    # 3) versionCode / versionName (선택)
    vc = os.environ.get("VERSION_CODE", "").strip()
    vn = os.environ.get("VERSION_NAME", "").strip()
    if vc:
        s2 = re.sub(r"versionCode\s+\d+", f"versionCode {int(vc)}", s, count=1)
        print("versionCode ->", vc, "(changed)" if s2 != s else "(no change)")
        s = s2
    if vn:
        s2 = re.sub(r'versionName\s+"[^"]*"', f'versionName "{vn}"', s, count=1)
        print("versionName ->", vn, "(changed)" if s2 != s else "(no change)")
        s = s2

    GRADLE.write_text(s, encoding="utf-8")
    print("OK: android/app/build.gradle 갱신 완료")

    patch_main_activity()
    patch_launcher_icons()
    patch_admob_manifest()
    patch_splash_theme()


# ---------------------------------------------------------------------------
# v1.1 + v1.1.1 + v1.5.0: MainActivity.java (전체 파일을 한 번에 기록 — 멱등)
#   · FLAG_KEEP_SCREEN_ON        (v1.1)  화면 꺼짐 방지 이중화
#   · setTextZoom(100)           (v1.1.1) 기기 시스템 글자 크기(fontScale) 무시
#   · SplashScreen.installSplashScreen + setKeepOnScreenCondition + BgtNative 브리지 (v1.5.0)
#       네이티브(시스템) 스플래시는 배경색 #071629 만 보여주고,
#       HTML 오프닝 스플래시가 첫 프레임에 그려질 때까지 유지한 뒤 해제한다.
#       → 네이티브 스플래시 → WebView HTML 스플래시 전환에서 30 버튼 크기·위치 점프 0px,
#         배경색 깜빡임 0 (창·시스템 바·WebView 배경 모두 #071629).
# ---------------------------------------------------------------------------
MAIN_ACTIVITY_JAVA = """package com.huni681.boardgametimer;

import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import androidx.core.splashscreen.SplashScreen;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    // v1.5.0: 시스템 스플래시 배경색 (styles.xml 의 splash_bg 와 같은 값)
    private static final int SPLASH_BG = Color.parseColor("#071629");

    private volatile boolean webSplashReady = false;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());

    @Override
    public void onCreate(Bundle savedInstanceState) {
        // v1.5.0 (최우선): 시스템 스플래시는 배경색 #071629 만 보여준다
        // (styles.xml: windowSplashScreenAnimatedIcon = transparent, windowSplashScreenBackground = splash_bg).
        // 기본값(Theme.SplashScreen 의 ?android:colorBackground + sym_def_app_icon)은 낮/밤 모드에 따라
        // 배경색이 달라지고, 288dp 상자(보이는 원 192dp) 정중앙에 다른 아이콘을 그려
        // HTML 오프닝의 30 버튼(min(82vw,330px) · 화면 위쪽 35% 높이)과 크기·위치가 달라 "흔들림"으로 보였다.
        final SplashScreen splashScreen = SplashScreen.installSplashScreen(this);
        super.onCreate(savedInstanceState);
        // HTML 오프닝 스플래시가 실제로 그려질 때(BgtNative.splashReady())까지 시스템 스플래시 유지
        splashScreen.setKeepOnScreenCondition(() -> !webSplashReady);

        // FLAG_KEEP_SCREEN_ON: 웹뷰 wakeLock 이 풀려도 타이머 화면이 꺼지지 않게 네이티브로 이중 차단
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        // 창·시스템 바도 스플래시와 같은 배경색으로 고정 (흰색·회색 번쩍임 방지)
        getWindow().setStatusBarColor(SPLASH_BG);
        getWindow().setNavigationBarColor(SPLASH_BG);

        if (getBridge() != null && getBridge().getWebView() != null) {
            final WebView webView = getBridge().getWebView();
            // v1.1.1: 기기 시스템 글자 크기(fontScale)와 무관하게 디자인된 100% 크기로 고정
            webView.getSettings().setTextZoom(100);
            webView.setBackgroundColor(SPLASH_BG);
            // v1.5.0: HTML 오프닝 스플래시가 그려지면 알려주는 브리지 (index.html nativeSplashHandoff)
            webView.addJavascriptInterface(new SplashBridge(), "BgtNative");
        }
        // 안전장치: 웹이 신호를 못 보내도 3초 뒤에는 스플래시를 해제한다 (무한 대기 방지)
        mainHandler.postDelayed(this::releaseWebSplash, 3000L);
    }

    private void releaseWebSplash() {
        if (webSplashReady) return;
        webSplashReady = true;
        // pre-draw 리스너가 다시 평가되어 첫 프레임을 그리도록 요청한다
        View decor = getWindow() != null ? getWindow().getDecorView() : null;
        if (decor != null) decor.invalidate();
    }

    private class SplashBridge {
        @JavascriptInterface
        public void splashReady() {
            mainHandler.post(() -> releaseWebSplash());
        }
    }
}
"""


def patch_main_activity():
    """MainActivity.java 를 v1.5.0 전체본으로 기록한다 (매 빌드 멱등)."""
    hits = list(pathlib.Path("android/app/src/main/java").glob("**/MainActivity.java"))
    if not hits:
        print("WARN: MainActivity.java 를 찾지 못해 패치를 건너뜀")
        return
    target = hits[0]
    src = target.read_text(encoding="utf-8")
    new = MAIN_ACTIVITY_JAVA
    if src == new:
        print("skip: MainActivity 이미 v1.5.0 본")
        return
    target.write_text(new, encoding="utf-8")
    print("patched: MainActivity v1.5.0 (KEEP_SCREEN_ON + setTextZoom + SplashScreen 핸드오프)")


# ---------------------------------------------------------------------------
# v1.5.0 (최우선): 네이티브 스플래시 흔들림 제거 — 테마/리소스 패치
#   · styles.xml: AppTheme.NoActionBarLaunch = Theme.SplashScreen 상속 + 배경색 splash_bg + 아이콘 투명
#       (기본 Theme.SplashScreen 의 ?android:colorBackground + @android:drawable/sym_def_app_icon 제거)
#     AppTheme.NoActionBar = windowBackground/상태바/내비바 splash_bg (스플래시 걷힌 뒤 흰 창 번쩍임 0)
#   · colors.xml: splash_bg = #071629 (웹 스플래시·capacitor.config/android.backgroundColor 와 동일)
#   · 템플릿 기본 splash.png(Capacitor 로고, 흰 배경) 11개 삭제 — 어떤 화면에도 남지 않게
# ---------------------------------------------------------------------------
SPLASH_BG_HEX = "#071629"

COLORS_XML = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <!-- v1.5.0: 스플래시·창·WebView 공통 배경색 (index.html 의 bg 색상 변수 · capacitor.config.json backgroundColor 와 동일) -->
    <color name="splash_bg">#071629</color>
</resources>
"""

STYLES_XML = """<?xml version="1.0" encoding="utf-8"?>
<resources>

    <!-- Base application theme. -->
    <style name="AppTheme" parent="Theme.AppCompat.Light.DarkActionBar">
        <!-- Customize your theme here. -->
        <item name="colorPrimary">@color/colorPrimary</item>
        <item name="colorPrimaryDark">@color/colorPrimaryDark</item>
        <item name="colorAccent">@color/colorAccent</item>
    </style>

    <!-- v1.5.0: 스플래시 이후 화면 테마 — 창 배경·시스템 바를 스플래시와 같은 #071629 로 고정한다.
         (AppCompat DayNight 기본 windowBackground 는 낮 모드에서 흰색이라 첫 프레임에 번쩍일 수 있었다) -->
    <style name="AppTheme.NoActionBar" parent="Theme.AppCompat.DayNight.NoActionBar">
        <item name="windowActionBar">false</item>
        <item name="windowNoTitle">true</item>
        <item name="android:background">@null</item>
        <item name="android:windowBackground">@color/splash_bg</item>
        <item name="android:statusBarColor">@color/splash_bg</item>
        <item name="android:navigationBarColor">@color/splash_bg</item>
        <item name="android:windowLightStatusBar">false</item>
    </style>

    <!-- v1.5.0 (최우선): 네이티브 스플래시는 배경색 #071629 만 (아이콘 투명).
         아이콘(30 버튼)은 HTML 오프닝 스플래시가 최종 크기·위치로 한 번만 그린다.
         MainActivity 가 BgtNative.splashReady() 를 받을 때까지 이 스플래시를 유지한다.
         → 네이티브 스플래시 → HTML 스플래시 전환에서 크기·위치 점프 0px, 배경색 깜빡임 0, 애니메이션 0. -->
    <style name="AppTheme.NoActionBarLaunch" parent="Theme.SplashScreen">
        <item name="windowSplashScreenBackground">@color/splash_bg</item>
        <item name="windowSplashScreenAnimatedIcon">@android:color/transparent</item>
        <item name="postSplashScreenTheme">@style/AppTheme.NoActionBar</item>
        <item name="android:windowBackground">@color/splash_bg</item>
        <item name="android:statusBarColor">@color/splash_bg</item>
        <item name="android:navigationBarColor">@color/splash_bg</item>
        <item name="android:windowLightStatusBar">false</item>
    </style>
</resources>
"""


def patch_splash_theme():
    """v1.5.0: 스플래시 테마(styles.xml) · 색(colors.xml) 기록 + 템플릿 기본 splash.png 삭제."""
    res = pathlib.Path("android/app/src/main/res")
    if not res.exists():
        print("WARN: android/app/src/main/res 가 없어 스플래시 테마 패치를 건너뜀")
        return
    values = res / "values"
    values.mkdir(parents=True, exist_ok=True)
    (values / "colors.xml").write_text(COLORS_XML, encoding="utf-8")
    (values / "styles.xml").write_text(STYLES_XML, encoding="utf-8")
    print("patched: styles.xml / colors.xml (스플래시 배경 #071629 · 아이콘 투명)")
    removed = 0
    for png in sorted(res.glob("drawable*/splash.png")):
        png.unlink()
        removed += 1
    print(f"patched: 템플릿 기본 splash.png 삭제 {removed}개")


# ---------------------------------------------------------------------------
# v1.1.1: 안드로이드 런처 아이콘을 '30' 앱 아이콘으로 고정
#   (npx cap add/sync 후 Capacitor 기본 아이콘으로 되돌아가지 않게 매 빌드 때 복사)
#   원본 키트: scripts/launcher_icons/ (build_tools/make_launcher_icons.py 가 생성)
# ---------------------------------------------------------------------------
def patch_launcher_icons():
    """scripts/launcher_icons/* → android/app/src/main/res/* (mipmap-* + values/ic_launcher_background.xml + anydpi-v26)."""
    src_root = pathlib.Path(__file__).resolve().parent / "launcher_icons"
    res = pathlib.Path("android/app/src/main/res")
    if not src_root.exists():
        print("WARN: scripts/launcher_icons 가 없어 런처 아이콘 패치를 건너뜀")
        return
    if not res.exists():
        print("WARN: android/app/src/main/res 가 없어 런처 아이콘 패치를 건너뜀")
        return
    count = 0
    for p in sorted(src_root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(src_root)
        if rel.name == "launcher_icons_preview.png" or rel.name.startswith("."):
            continue
        dst = res / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(p.read_bytes())
        count += 1
    print(f"patched: launcher icons copied ({count} files → android/app/src/main/res)")


# ---------------------------------------------------------------------------
# v1.2.0: Google AdMob App ID meta-data (AndroidManifest.xml)
#   com.google.android.gms.ads.APPLICATION_ID = ca-app-pub-9410430560418307~3183845616
#   이 meta-data 가 없으면 AdMob SDK 초기화 시 앱이 즉시 종료된다.
# ---------------------------------------------------------------------------
ADMOB_APP_ID = "ca-app-pub-9410430560418307~3183845616"


def patch_admob_manifest():
    target = pathlib.Path("android/app/src/main/AndroidManifest.xml")
    if not target.exists():
        print("WARN: AndroidManifest.xml 이 없어 AdMob meta-data 패치를 건너뜀")
        return
    src = target.read_text(encoding="utf-8")
    if "com.google.android.gms.ads.APPLICATION_ID" in src:
        print("skip: AdMob APPLICATION_ID meta-data 이미 존재")
        return
    meta = (
        '        <meta-data\n'
        '            android:name="com.google.android.gms.ads.APPLICATION_ID"\n'
        '            android:value="' + ADMOB_APP_ID + '" />\n\n'
    )
    idx = src.find("<activity")
    if idx == -1:
        print("WARN: <activity> 를 찾지 못해 AdMob meta-data 를 넣지 못함")
        return
    # <application ...> 여는 태그 바로 다음(첫 activity 앞)에 삽입
    line_start = src.rfind("\n", 0, idx) + 1
    src = src[:line_start] + "\n" + meta + src[line_start:]
    target.write_text(src, encoding="utf-8")
    print("patched: AndroidManifest.xml AdMob APPLICATION_ID meta-data 추가")


if __name__ == "__main__":
    main()
