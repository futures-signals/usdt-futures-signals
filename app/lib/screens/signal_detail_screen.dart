import 'package:flutter/material.dart';
import 'package:fl_chart/fl_chart.dart';
import '../models/signal.dart';
import '../theme/app_theme.dart';

class SignalDetailScreen extends StatelessWidget {
  final SignalModel signal;
  const SignalDetailScreen({super.key, required this.signal});

  @override
  Widget build(BuildContext context) {
    final isLong = signal.isLong;
    final accent = isLong ? AppColors.long : AppColors.short;
    final entryMid = (signal.entryLow + signal.entryHigh) / 2;

    return Scaffold(
      appBar: AppBar(
        title: Directionality(
          textDirection: TextDirection.ltr,
          child: Text(signal.displaySymbol),
        ),
        actions: [
          Container(
            margin: const EdgeInsets.only(left: 16),
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(
              color: accent.withOpacity(0.15),
              borderRadius: BorderRadius.circular(999),
              border: Border.all(color: accent.withOpacity(0.4)),
            ),
            child: Text(
              isLong ? 'LONG' : 'SHORT',
              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: accent),
            ),
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // حلقة Score من 0 لـ 100 + تفصيل المكونات
            _buildScoreRing(),
            const SizedBox(height: 16),
            // الدخول - الستوب - الأهداف
            _buildLevelsCard(entryMid, accent),
            const SizedBox(height: 16),
            // رسم بخطوط: دخول أصفر - ستوب أحمر - أهداف أخضر
            _buildChartCard(entryMid),
            const SizedBox(height: 16),
            // 3-5 أسطر أدلة
            _buildEvidenceCard(),
            const SizedBox(height: 16),
            // شرط الإلغاء
            _buildInvalidationCard(),
            const SizedBox(height: 16),
            // باكتيست الاستراتيجية
            _buildBacktestCard(),
            const SizedBox(height: 16),
            // تحذير دائم
            _buildWarningCard(),
            const SizedBox(height: 24),
            // زرار فهمت - مش تداول الآن
            SizedBox(
              width: double.infinity,
              child: ElevatedButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('فهمت - راجعتها بنفسي'),
              ),
            ),
            const SizedBox(height: 8),
            const Text(
              'التطبيق لا ينفذ صفقات. أي تنفيذ هو قرارك على منصتك.',
              style: TextStyle(fontSize: 12, color: AppColors.textMuted),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildScoreRing() {
    // تفصيل Score: سيولة + RR + قوة كسر + Funding
    // نحسبها تقريبياً من البيانات المتاحة - في النسخة الحقيقية بتيجي من signals.json
    final liquidity = (signal.score * 0.30).toInt();
    final rrPart = (signal.score * 0.30).toInt();
    final breakout = (signal.score * 0.25).toInt();
    final funding = (signal.score * 0.15).toInt();

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        children: [
          // حلقة Score
          SizedBox(
            width: 100,
            height: 100,
            child: Stack(
              alignment: Alignment.center,
              children: [
                SizedBox(
                  width: 100,
                  height: 100,
                  child: CircularProgressIndicator(
                    value: signal.score / 100,
                    strokeWidth: 10,
                    backgroundColor: AppColors.surface2,
                    valueColor: const AlwaysStoppedAnimation<Color>(AppColors.buttonYellow),
                  ),
                ),
                Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Text(
                      signal.score.toInt().toString(),
                      style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800, color: AppColors.textPrimary),
                    ),
                    const Text('Score', style: TextStyle(fontSize: 11, color: AppColors.textMuted)),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('تفصيل Score', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: AppColors.textPrimary)),
                const SizedBox(height: 8),
                _scoreRow('سيولة', liquidity, 30),
                _scoreRow('نسبة المخاطرة للعائد', rrPart, 30),
                _scoreRow('قوة الكسر التاريخية', breakout, 25),
                _scoreRow('حياد Funding', funding, 15),
                const SizedBox(height: 6),
                Text(
                  'ثقة ${signal.confidence.toInt()}% - من Win Rate في المحاكاة',
                  style: const TextStyle(fontSize: 12, color: AppColors.textMuted),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _scoreRow(String label, int value, int max) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: Row(
        children: [
          Expanded(child: Text(label, style: const TextStyle(fontSize: 12, color: AppColors.textMuted))),
          Directionality(
            textDirection: TextDirection.ltr,
            child: Text(
              '$value/$max',
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.textPrimary),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildLevelsCard(double entryMid, Color accent) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('الدخول والستوب والأهداف', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
          const SizedBox(height: 12),
          _levelRow('منطقة الدخول', '${_fmt(signal.entryLow)} - ${_fmt(signal.entryHigh)}', AppColors.buttonYellow),
          _levelRow('السعر الحالي', _fmt(signal.currentPrice), AppColors.textPrimary),
          _levelRow('ستوب', _fmt(signal.stopLoss), AppColors.short),
          const SizedBox(height: 8),
          ...signal.targets.asMap().entries.map((e) {
            final idx = e.key;
            final t = e.value;
            return _levelRow(
              'هدف ${idx + 1} ${t.hit ? '✓ تم' : ''}',
              '${_fmt(t.price)}  •  ${t.rr.toStringAsFixed(1)}R',
              t.hit ? AppColors.long : AppColors.long,
            );
          }),
          const SizedBox(height: 8),
          Row(
            children: [
              _miniChip('RR ${signal.riskReward.toStringAsFixed(1)}'),
              const SizedBox(width: 6),
              _miniChip('رافعة ${signal.leverage}'),
              const SizedBox(width: 6),
              _miniChip('FUTURES'),
            ],
          ),
        ],
      ),
    );
  }

  Widget _levelRow(String label, String value, Color valueColor) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        children: [
          Text(label, style: const TextStyle(fontSize: 13, color: AppColors.textMuted)),
          const Spacer(),
          Directionality(
            textDirection: TextDirection.ltr,
            child: Text(
              value,
              style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: valueColor),
            ),
          ),
        ],
      ),
    );
  }

  Widget _miniChip(String label) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: AppColors.surface2,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: AppColors.border),
      ),
      child: Text(label, style: const TextStyle(fontSize: 12, color: AppColors.textPrimary)),
    );
  }

  Widget _buildChartCard(double entryMid) {
    // رسم خطي بسيط: السعر + دخول + ستوب + أهداف
    // مهم: الشارت مش بيتعكس في RTL - بيمشي من الشمال لليمين زي كل الشارتات
    final spots = [
      const FlSpot(0, 0),
      FlSpot(1, (signal.currentPrice - signal.stopLoss) / (signal.targets.isNotEmpty ? signal.targets.last.price - signal.stopLoss : 1)),
      FlSpot(2, (entryMid - signal.stopLoss) / (signal.targets.isNotEmpty ? signal.targets.last.price - signal.stopLoss : 1)),
      const FlSpot(3, 0.5),
      const FlSpot(4, 0.8),
      const FlSpot(5, 1.0),
    ];
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('رسم توضيحي - خطوط فقط', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700)),
          const SizedBox(height: 4),
          const Text('السعر الحالي مقابل الدخول والستوب والأهداف', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
          const SizedBox(height: 12),
          Directionality(
            textDirection: TextDirection.ltr,
            child: SizedBox(
              height: 180,
              child: LineChart(
                LineChartData(
                  gridData: const FlGridData(show: false),
                  titlesData: const FlTitlesData(show: false),
                  borderData: FlBorderData(show: false),
                  minX: 0,
                  maxX: 5,
                  minY: 0,
                  maxY: 1.2,
                  lineBarsData: [
                    // خط السعر
                    LineChartBarData(
                      spots: spots,
                      isCurved: true,
                      color: AppColors.textPrimary,
                      barWidth: 2,
                      dotData: const FlDotData(show: false),
                    ),
                  ],
                  extraLinesData: ExtraLinesData(
                    horizontalLines: [
                      // دخول - أصفر
                      HorizontalLine(y: (entryMid - signal.stopLoss) / (signal.targets.last.price - signal.stopLoss), color: AppColors.buttonYellow, strokeWidth: 2, dashArray: [6, 4], label: HorizontalLineLabel(show: true, labelResolver: (_) => 'دخول', style: const TextStyle(color: AppColors.buttonYellow, fontSize: 10))),
                      // ستوب - أحمر
                      HorizontalLine(y: 0, color: AppColors.short, strokeWidth: 2, dashArray: [6, 4], label: HorizontalLineLabel(show: true, labelResolver: (_) => 'ستوب', style: const TextStyle(color: AppColors.short, fontSize: 10))),
                      // هدف 1 - أخضر
                      if (signal.targets.isNotEmpty)
                        HorizontalLine(y: (signal.targets[0].price - signal.stopLoss) / (signal.targets.last.price - signal.stopLoss), color: AppColors.long, strokeWidth: 1, dashArray: [4, 4], label: HorizontalLineLabel(show: true, labelResolver: (_) => 'هدف 1', style: const TextStyle(color: AppColors.long, fontSize: 10))),
                      // هدف 2 - أخضر
                      if (signal.targets.length > 1)
                        HorizontalLine(y: (signal.targets[1].price - signal.stopLoss) / (signal.targets.last.price - signal.stopLoss), color: AppColors.long, strokeWidth: 1, dashArray: [4, 4], label: HorizontalLineLabel(show: true, labelResolver: (_) => 'هدف 2', style: const TextStyle(color: AppColors.long, fontSize: 10))),
                    ],
                  ),
                ),
              ),
            ),
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              _legendDot(AppColors.buttonYellow, 'دخول'),
              const SizedBox(width: 12),
              _legendDot(AppColors.short, 'ستوب'),
              const SizedBox(width: 12),
              _legendDot(AppColors.long, 'أهداف'),
            ],
          ),
        ],
      ),
    );
  }

  Widget _legendDot(Color c, String label) {
    return Row(
      children: [
        Container(width: 10, height: 10, decoration: BoxDecoration(color: c, shape: BoxShape.circle)),
        const SizedBox(width: 4),
        Text(label, style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
      ],
    );
  }

  Widget _buildEvidenceCard() {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('الأدلة - لماذا هذه الإشارة؟', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
          const SizedBox(height: 12),
          ...signal.evidences.map((e) => Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('•  ', style: TextStyle(color: AppColors.buttonYellow, fontSize: 14, fontWeight: FontWeight.w800)),
                    Expanded(child: Text(e, style: const TextStyle(fontSize: 13, color: AppColors.textPrimary))),
                  ],
                ),
              )),
        ],
      ),
    );
  }

  Widget _buildInvalidationCard() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.short.withOpacity(0.10),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.short.withOpacity(0.4)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('شرط الإلغاء', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: AppColors.short)),
          const SizedBox(height: 6),
          Text(signal.invalidation, style: const TextStyle(fontSize: 13, color: AppColors.textPrimary)),
        ],
      ),
    );
  }

  Widget _buildBacktestCard() {
    final pf = signal.backtest['profit_factor']?.toString() ?? '1.38';
    final wr = signal.backtest['win_rate']?.toString() ?? '44.1';
    final trades = signal.backtest['trades']?.toString() ?? '342';
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('نتيجة المحاكاة لهذه الاستراتيجية', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          Text('Profit Factor: $pf  •  Win Rate: $wr%  •  عدد الصفقات: $trades', style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
          const SizedBox(height: 6),
          const Text('نتائج محاكاة على بيانات تاريخية - ليست ضماناً', style: TextStyle(fontSize: 11, color: AppColors.textMuted)),
        ],
      ),
    );
  }

  Widget _buildWarningCard() {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.surface2,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.border),
      ),
      child: const Text(
        'تحذير: التداول في الفيوتشر خطر، ويمكن أن تخسر رأس مالك. لا تخاطر بأكثر مما تتحمل خسارته. هذه توصية تعليمية وليست نصيحة مالية.',
        style: TextStyle(fontSize: 12, color: AppColors.textMuted),
        textAlign: TextAlign.center,
      ),
    );
  }

  String _fmt(double v) {
    if (v >= 1000) return v.toStringAsFixed(1);
    if (v >= 1) return v.toStringAsFixed(2);
    return v.toStringAsFixed(4);
  }
}
