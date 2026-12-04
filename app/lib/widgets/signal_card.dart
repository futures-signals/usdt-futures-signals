import 'package:flutter/material.dart';
import '../models/signal.dart';
import '../theme/app_theme.dart';

// ودجت واحد لكل الحالات - بيتحكم فيه Enum
// الحالات: active - waitingRetest - target1Hit - target2Hit - stopped - expired - cancelled
class SignalCard extends StatelessWidget {
  final SignalModel signal;
  final VoidCallback? onTap;

  const SignalCard({super.key, required this.signal, this.onTap});

  @override
  Widget build(BuildContext context) {
    final isLong = signal.isLong;
    final accent = isLong ? AppColors.long : AppColors.short;

    return GestureDetector(
      onTap: onTap,
      child: Container(
        decoration: BoxDecoration(
          color: AppColors.surface,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: AppColors.border),
        ),
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // الصف 1: اسم العملة + بادج LONG/SHORT + شارة Score
            _buildHeader(accent),
            const SizedBox(height: 12),
            // الصف 2: منطقة الدخول + السعر الحالي
            _buildEntryRow(),
            const SizedBox(height: 12),
            // الصف 3: الأهداف 0/3 - ثلاث حبوب كل واحدة سعر ونسبة
            _buildTargetsRow(),
            const SizedBox(height: 12),
            // الصف 4: Chips - ستوب + رافعة + FUTURES + وقت
            _buildChipsRow(),
            const SizedBox(height: 10),
            // شريط تقدم الأهداف - 0/3
            _buildProgressBar(accent),
            // لو الحالة مش نشطة، اعرض شريط حالة
            if (signal.status != SignalStatus.active) ...[
              const SizedBox(height: 10),
              _buildStatusBanner(),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildHeader(Color accent) {
    return Row(
      children: [
        // اسم العملة - LTR مستقل
        Directionality(
          textDirection: TextDirection.ltr,
          child: Text(
            signal.displaySymbol,
            style: const TextStyle(
              fontSize: 18,
              fontWeight: FontWeight.w800,
              color: AppColors.textPrimary,
              fontFeatures: [FontFeature.tabularFigures()],
            ),
          ),
        ),
        const SizedBox(width: 8),
        // بادج LONG / SHORT
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
          decoration: BoxDecoration(
            color: accent.withOpacity(0.15),
            borderRadius: BorderRadius.circular(999),
            border: Border.all(color: accent.withOpacity(0.4)),
          ),
          child: Text(
            signal.isLong ? 'LONG' : 'SHORT',
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w800,
              color: accent,
              fontFeatures: const [FontFeature.tabularFigures()],
            ),
          ),
        ),
        const Spacer(),
        // شارة Score - حلقة صغيرة
        _buildScoreBadge(accent),
      ],
    );
  }

  Widget _buildScoreBadge(Color accent) {
    return Container(
      width: 44,
      height: 44,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: AppColors.surface2,
        border: Border.all(color: AppColors.border),
      ),
      child: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Text(
              signal.score.toInt().toString(),
              style: const TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w800,
                color: AppColors.textPrimary,
                fontFeatures: [FontFeature.tabularFigures()],
              ),
            ),
            const Text(
              'Score',
              style: TextStyle(fontSize: 8, color: AppColors.textMuted),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildEntryRow() {
    return Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('منطقة الدخول', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
              const SizedBox(height: 4),
              // كل سعر في Text LTR مستقل - قاعدة RTL
              Directionality(
                textDirection: TextDirection.ltr,
                child: Text(
                  '${_fmt(signal.entryLow)} - ${_fmt(signal.entryHigh)}',
                  style: const TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
                    color: AppColors.textPrimary,
                    fontFeatures: [FontFeature.tabularFigures()],
                  ),
                ),
              ),
            ],
          ),
        ),
        Column(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            const Text('السعر الحالي', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
            const SizedBox(height: 4),
            Directionality(
              textDirection: TextDirection.ltr,
              child: Text(
                _fmt(signal.currentPrice),
                style: TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.w700,
                  color: signal.isInEntryZone ? AppColors.long : AppColors.textPrimary,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildTargetsRow() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Text('الأهداف', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
            const Spacer(),
            // 0/3 - LTR
            Directionality(
              textDirection: TextDirection.ltr,
              child: Text(
                '${signal.hitCount}/${signal.targets.length}',
                style: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                  color: AppColors.textPrimary,
                  fontFeatures: [FontFeature.tabularFigures()],
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Row(
          children: signal.targets.asMap().entries.map((e) {
            final idx = e.key;
            final t = e.value;
            final isHit = t.hit;
            // نسبة الهدف من الدخول
            final entryMid = (signal.entryLow + signal.entryHigh) / 2;
            final pct = entryMid == 0 ? 0.0 : ((t.price - entryMid).abs() / entryMid * 100);
            return Expanded(
              child: Padding(
                padding: EdgeInsets.only(left: idx < signal.targets.length - 1 ? 6 : 0),
                child: Container(
                  padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 6),
                  decoration: BoxDecoration(
                    color: isHit ? AppColors.long.withOpacity(0.15) : AppColors.surface2,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: isHit ? AppColors.long.withOpacity(0.5) : AppColors.border,
                    ),
                  ),
                  child: Column(
                    children: [
                      Text(
                        isHit ? '✓ هدف ${idx + 1}' : 'هدف ${idx + 1}',
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w700,
                          color: isHit ? AppColors.long : AppColors.textMuted,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Directionality(
                        textDirection: TextDirection.ltr,
                        child: Text(
                          _fmt(t.price),
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w700,
                            color: AppColors.textPrimary,
                            fontFeatures: [FontFeature.tabularFigures()],
                          ),
                        ),
                      ),
                      const SizedBox(height: 2),
                      Directionality(
                        textDirection: TextDirection.ltr,
                        child: Text(
                          '${pct.toStringAsFixed(2)}%',
                          style: const TextStyle(
                            fontSize: 11,
                            color: AppColors.textMuted,
                            fontFeatures: [FontFeature.tabularFigures()],
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            );
          }).toList(),
        ),
      ],
    );
  }

  Widget _buildChipsRow() {
    return Wrap(
      spacing: 6,
      runSpacing: 6,
      children: [
        _chip('ستوب ${_fmt(signal.stopLoss)}', AppColors.short),
        _chip('رافعة ${signal.leverage}', AppColors.textMuted),
        _chip('FUTURES', AppColors.info),
        _chip(signal.updatedAt, AppColors.textMuted),
      ],
    );
  }

  Widget _chip(String label, Color color) {
    // لو Label فيه سعر، لازم يبقى LTR مستقل
    final isPriceChip = label.contains('ستوب');
    if (isPriceChip) {
      return Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: AppColors.surface2,
          borderRadius: BorderRadius.circular(999),
          border: Border.all(color: AppColors.border),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text('ستوب ', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
            Directionality(
              textDirection: TextDirection.ltr,
              child: Text(
                _fmt(signal.stopLoss),
                style: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                  color: AppColors.short,
                  fontFeatures: [FontFeature.tabularFigures()],
                ),
              ),
            ),
          ],
        ),
      );
    }
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: AppColors.surface2,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: AppColors.border),
      ),
      child: Text(label, style: TextStyle(fontSize: 12, color: color)),
    );
  }

  Widget _buildProgressBar(Color accent) {
    return Column(
      children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(999),
          child: LinearProgressIndicator(
            value: signal.progress,
            minHeight: 6,
            backgroundColor: AppColors.surface2,
            valueColor: AlwaysStoppedAnimation<Color>(accent),
          ),
        ),
        const SizedBox(height: 4),
        Row(
          children: [
            Text(
              'تقدم الأهداف: ${signal.hitCount} من ${signal.targets.length}',
              style: const TextStyle(fontSize: 11, color: AppColors.textMuted),
            ),
            const Spacer(),
            Text(
              'ثقة ${signal.confidence.toInt()}%',
              style: const TextStyle(fontSize: 11, color: AppColors.textMuted),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildStatusBanner() {
    String text;
    Color color;
    switch (signal.status) {
      case SignalStatus.waitingRetest:
        text = 'تحت المراقبة - مستني تأكيد 15m';
        color = AppColors.warning;
        break;
      case SignalStatus.target1Hit:
        text = 'وصل لهدف 1 - انقل الستوب للدخول';
        color = AppColors.long;
        break;
      case SignalStatus.target2Hit:
        text = 'وصل لهدف 2';
        color = AppColors.long;
        break;
      case SignalStatus.stopped:
        text = 'ضرب ستوب - الصفقة انتهت';
        color = AppColors.short;
        break;
      case SignalStatus.expired:
        text = 'انتهى الوقت - السعر طار من غير إعادة اختبار';
        color = AppColors.textMuted;
        break;
      case SignalStatus.cancelled:
        text = 'ملغاة - ${signal.invalidation}';
        color = AppColors.short;
        break;
      default:
        text = '';
        color = AppColors.textMuted;
    }
    if (text.isEmpty) return const SizedBox.shrink();
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: color.withOpacity(0.12),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: color.withOpacity(0.3)),
      ),
      child: Text(text, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: color)),
    );
  }

  String _fmt(double v) {
    if (v >= 1000) return v.toStringAsFixed(1);
    if (v >= 100) return v.toStringAsFixed(2);
    if (v >= 1) return v.toStringAsFixed(2);
    return v.toStringAsFixed(4);
  }
}
