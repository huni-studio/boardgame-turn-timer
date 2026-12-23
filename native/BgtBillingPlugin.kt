/*
 * BgtBillingPlugin.kt — (선택 구성) 자체 얇은 Capacitor 플러그인 샘플
 * ---------------------------------------------------------------------------
 * · 기본 권장 구성은 android_build_kit/BUILD_GUIDE_KO.md 의 "기성 플러그인
 *   (capacitor-plugin-cdv-purchase)" 이며, 이 파일은 그 패키지를 쓰지 않고
 *   Play Billing Library와 직접 연결하고 싶을 때의 대체(reference) 구현입니다.
 * · www/index.html 의 Billing 모듈은 아래 Capacitor 플러그인 이름/메서드/
 *   반환 형태를 그대로 호출합니다:
 *       Capacitor.Plugins.BgtBilling.getOwnedSkus()   -> { skus: string[] }
 *       Capacitor.Plugins.BgtBilling.purchase({ sku }) -> { status, sku, message? }
 *       Capacitor.Plugins.BgtBilling.restorePurchases() -> { skus: string[] }
 *     status: 'purchased' | 'cancelled' | 'pending' | 'error'
 * · 이 파일은 "설계 예시"입니다. 실제 프로젝트에 넣으려면
 *   android/app/src/main/java/com/huni681/boardgametimer/billing/ 에 복사하고
 *   android/app/build.gradle 에 아래 의존성을 추가한 뒤
 *   MainActivity 에서 registerPlugin(BgtBillingPlugin::class.java) 하세요.
 *
 *       dependencies { implementation("com.android.billingclient:billing-ktx:8.3.0") }
 *
 *   (2026-12 기준 최신은 9.2.1 이지만 8.3.0 계열 API로 작성)
 * · 상품 ID/가격(확정): unlock_4p 1,900원 / unlock_6p 2,900원 /
 *                       upgrade_4p_to_6p 1,000원 (unlock_4p 보유자 전용)
 * · GitHub Actions에서 Gradle 빌드/실기기 결제 테스트로 검증이 필요한 초안입니다.
 */
package com.huni681.boardgametimer.billing

import com.android.billingclient.api.*
import com.getcapacitor.JSArray
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin

@CapacitorPlugin(name = "BgtBilling")
class BgtBillingPlugin : Plugin(), PurchasesUpdatedListener, BillingClientStateListener {

    private lateinit var billingClient: BillingClient
    private var pendingCall: PluginCall? = null
    private var pendingSku: String? = null

    private val productIds = listOf("unlock_4p", "unlock_6p", "upgrade_4p_to_6p")

    override fun load() {
        billingClient = BillingClient.newBuilder(context)
            .setListener(this)
            .enablePendingPurchases(
                PendingPurchasesParams.newBuilder().enableOneTimeProducts().build()
            )
            .build()
        billingClient.startConnection(this)
    }

    override fun onBillingSetupFinished(billingResult: BillingResult) { /* 연결 준비 완료 */ }
    override fun onBillingServiceDisconnected() { billingClient.startConnection(this) }

    private fun ownedFromPurchases(purchases: List<Purchase>): JSArray {
        val owned = LinkedHashSet<String>()
        for (p in purchases) {
            if (p.purchaseState != Purchase.PurchaseState.PURCHASED) continue
            // 미승인 구매는 acknowledge 후 소유로 처리
            if (!p.isAcknowledged) acknowledge(p)
            owned.addAll(p.products.filter { it in productIds })
        }
        return JSArray().also { arr -> owned.forEach { arr.put(it) } }
    }

    private fun acknowledge(purchase: Purchase) {
        val params = AcknowledgePurchaseParams.newBuilder()
            .setPurchaseToken(purchase.purchaseToken)
            .build()
        billingClient.acknowledgePurchase(params) { _ -> }
    }

    private fun queryOwned(onDone: (JSArray) -> Unit) {
        val params = QueryPurchasesParams.newBuilder()
            .setProductType(BillingClient.ProductType.INAPP)
            .build()
        billingClient.queryPurchasesAsync(params) { result, purchases ->
            if (result.responseCode == BillingClient.BillingResponseCode.OK) onDone(ownedFromPurchases(purchases))
            else onDone(JSArray())
        }
    }

    @PluginMethod
    fun getOwnedSkus(call: PluginCall) {
        queryOwned { skus ->
            call.resolve(JSObject().put("skus", skus))
        }
    }

    @PluginMethod
    fun restorePurchases(call: PluginCall) {
        queryOwned { skus ->
            call.resolve(JSObject().put("skus", skus))
        }
    }

    @PluginMethod
    fun purchase(call: PluginCall) {
        val sku = call.getString("sku") ?: call.getString("productId")
        if (sku == null || sku !in productIds) {
            call.resolve(JSObject().put("status", "error").put("message", "알 수 없는 상품입니다."))
            return
        }
        if (pendingCall != null) {
            call.resolve(JSObject().put("status", "error").put("message", "이미 결제가 진행 중입니다."))
            return
        }
        pendingCall = call
        pendingSku = sku

        val product = QueryProductDetailsParams.Product.newBuilder()
            .setProductId(sku)
            .setProductType(BillingClient.ProductType.INAPP)
            .build()
        val params = QueryProductDetailsParams.newBuilder().setProductList(listOf(product)).build()
        billingClient.queryProductDetailsAsync(params) { result, detailsList ->
            if (result.responseCode != BillingClient.BillingResponseCode.OK || detailsList.isEmpty()) {
                finishPending("error", "상품 정보를 불러오지 못했습니다.")
                return@queryProductDetailsAsync
            }
            val flowParams = BillingFlowParams.newBuilder()
                .setProductDetailsParamsList(
                    listOf(
                        BillingFlowParams.ProductDetailsParams.newBuilder()
                            .setProductDetails(detailsList[0])
                            .build()
                    )
                )
                .build()
            val launched = billingClient.launchBillingFlow(activity, flowParams)
            if (launched.responseCode != BillingClient.BillingResponseCode.OK) {
                finishPending("error", launched.debugMessage)
            }
        }
    }

    override fun onPurchasesUpdated(billingResult: BillingResult, purchases: MutableList<Purchase>?) {
        when (billingResult.responseCode) {
            BillingClient.BillingResponseCode.OK -> {
                val hit = purchases?.firstOrNull { p ->
                    p.purchaseState == Purchase.PurchaseState.PURCHASED && pendingSku != null && pendingSku in p.products
                }
                if (hit != null) {
                    acknowledge(hit)
                    finishPending("purchased")
                } else {
                    finishPending("pending")
                }
            }
            BillingClient.BillingResponseCode.USER_CANCELED -> finishPending("cancelled")
            else -> finishPending("error", billingResult.debugMessage)
        }
    }

    private fun finishPending(status: String, message: String = "") {
        val call = pendingCall ?: return
        val sku = pendingSku
        pendingCall = null
        pendingSku = null
        call.resolve(
            JSObject()
                .put("status", status)
                .put("sku", sku)
                .put("message", message)
        )
    }
}
