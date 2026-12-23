/* =========================================================================
   billing-cdv-bundle.js — 스텁(stub)
   -------------------------------------------------------------------------
   웹 미리보기/PWA에서는 이 스텁이 그대로 로드되어 결제가 "시뮬레이션 모드"로
   동작합니다. Android(.aab) 빌드 때 GitHub Actions가
   android_build_kit/capacitor/billing-cdv-adapter.js 를 esbuild로 번들해서
   이 파일을 실제 Google Play Billing 브리지로 덮어씁니다.

   (빌드 후 이 파일은 window.BgtBillingAdapter = { getOwnedSkus, purchase, restore } 를
    정의하게 되며, index.html의 Billing 모듈이 자동으로 감지해 사용합니다.)
   ========================================================================= */
/* stub: no-op in web preview */
