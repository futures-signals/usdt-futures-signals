import 'package:flutter/material.dart';
import 'package:fl_chart/fl_chart.dart';
import '../theme/app_theme.dart';
class PerformanceScreen extends StatelessWidget {
  const PerformanceScreen({super.key});
  @override
  Widget build(BuildContext context) {
    // بيانات محاكاة - في النسخة الحقيقية بتيجي من backtest_summary.json
    final equitySpots = [
      const FlSpot(0, 100),
      const FlSpot(1, 102),
      const FlSpot(2, 98),
      const FlSpot(3, 105),
      const FlSpot(4, 101),
      const FlSpot(5, 108),
      const FlSpot(6, 112),
      const FlSpot(7, 106),
      const FlSpot(8, 118),
      const FlSpot(9, 121),
      const FlSpot(10, 115),
      const FlSpot(11, 128),
    ];
    final perCoin = [
      {'symbol': 'BTCUSDT', 'trades': 86, 'win': '45.3%', 'pf': '1.52'},
      {'symbol': 'ETHUSDT', 'trades': 74, 'win': '43.2%', 'pf': '1.35'},
      {'symbol': 'SOLUSDT', 'trades': 68, 'win': '41.1%', 'pf': '1.28'},
      {'symbol': 'BNBUSDT', 'trades': 52, 'win': '40.3%', 'pf': '1.12'},
      {'symbol': 'DOGEUSDT', 'trades': 62, 'win': '38.7%', 'pf': '0.98'},
    ];
    return Scaffold(
      appBar: AppBar(title: const Text('سجل الأداء')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // عبارة دائمة - ممنوع تتشال
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: AppColors.warning.withOpacity(0.12), borderRadius: BorderRadius.circular(12), border: Border.all(color: AppColors.warning.withOpacity(0.4))),
              child: const Text(
                'نتائج محاكاة (Backtest) على بيانات تاريخية - ليست نتائج حقيقية ولا ضمان لأداء مستقبلي.',
                style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
                textAlign: TextAlign.center,
              ),
            ),
            const SizedBox(height: 16),
            // Equity Curve
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(color: AppColors.surface, borderRadius: BorderRadius.circular(16), border: Border.all(color: AppColors.border)),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Equity Curve - محاكاة', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 4),
                  const Text('رأس مال افتراضي 100 - بعد التكاليف الكاملة', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
                  const SizedBox(height: 12),
                  Directionality(
                    textDirection: TextDirection.ltr,
                    child: SizedBox(
                      height: 200,
                      child: LineChart(
                        LineChartData(
                          gridData: const FlGridData(show: false),
                          titlesData: const FlTitlesData(show: false),
                          borderData: FlBorderData(show: false),
                          lineBarsData: [
                            LineChartBarData(
                              spots: equitySpots,
                              isCurved: true,
                              color: AppColors.long,
                              barWidth: 2,
                              dotData: const FlDotData(show: false),
                              belowBarData: BarAreaData(show: true, color: AppColors.long.withOpacity(0.1)),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),
            // Metrics
            Row(
              children: [
                _metric('Win Rate', '44.1%'),
                const SizedBox(width: 12),
                _metric('Profit Factor', '1.38'),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                _metric('Max Drawdown', '-24.5%'),
                const SizedBox(width: 12),
                _metric('عدد الصفقات', '342'),
              ],
            ),
            const SizedBox(height: 16),
            const Text('جدول لكل عملة', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Container(
              decoration: BoxDecoration(color: AppColors.surface, borderRadius: BorderRadius.circular(16), border: Border.all(color: AppColors.border)),
              child: Column(
                children: [
                  _tableHeader(),
                  ...perCoin.map((c) => _tableRow(c)),
                ],
              ),
            ),
            const SizedBox(height: 16),
            const Text(
              'ملاحظة: جدول العملات يشمل العملات الخاسرة أيضاً. لو عملة Profit Factor أقل من 1.0، معناها الاستراتيجية خسرت عليها في المحاكاة، وده طبيعي - الاستراتيجية لا تنجح على كل العملات.',
              style: TextStyle(fontSize: 12, color: AppColors.textMuted),
            ),
          ],
        ),
      ),
    );
  }
  Widget _metric(String label, String value) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(color: AppColors.surface, borderRadius: BorderRadius.circular(16), border: Border.all(color: AppColors.border)),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label, style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
            const SizedBox(height: 4),
            Directionality(
              textDirection: TextDirection.ltr,
              child: Text(value, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
            ),
          ],
        ),
      ),
    );
  }
  Widget _tableHeader() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: AppColors.border))),
      child: const Row(
        children: [
          Expanded(child: Text('العملة', style: TextStyle(fontSize: 12, color: AppColors.textMuted))),
          SizedBox(width: 60, child: Text('صفقات', style: TextStyle(fontSize: 12, color: AppColors.textMuted), textAlign: TextAlign.center)),
          SizedBox(width: 60, child: Text('Win', style: TextStyle(fontSize: 12, color: AppColors.textMuted), textAlign: TextAlign.center)),
          SizedBox(width: 60, child: Text('PF', style: TextStyle(fontSize: 12, color: AppColors.textMuted), textAlign: TextAlign.center)),
        ],
      ),
    );
  }
  Widget _tableRow(Map<String, String> c) {
    final pf = double.tryParse(c['pf'] ?? '0') ?? 0;
    final pfColor = pf >= 1.2 ? AppColors.long : (pf >= 1.0 ? AppColors.buttonYellow : AppColors.short);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: AppColors.border))),
      child: Row(
        children: [
          Expanded(
            child: Directionality(
              textDirection: TextDirection.ltr,
              child: Text((c['symbol'] ?? '').replaceAll('USDT', '') + '/USDT', style: const TextStyle(fontWeight: FontWeight.w700)),
            ),
          ),
          SizedBox(width: 60, child: Text(c['trades']?.toString() ?? '', textAlign: TextAlign.center, style: const TextStyle(fontFeatures: [FontFeature.tabularFigures()]))),
          SizedBox(width: 60, child: Text(c['win'] ?? '', textAlign: TextAlign.center, style: const TextStyle(fontFeatures: [FontFeature.tabularFigures()]))),
          SizedBox(
            width: 60,
            child: Text(c['pf'] ?? '', textAlign: TextAlign.center, style: TextStyle(color: pfColor, fontWeight: FontWeight.w700, fontFeatures: const [FontFeature.tabularFigures()])),
          ),
        ],
      ),
    );
  }
}
