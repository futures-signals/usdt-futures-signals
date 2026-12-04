import 'package:flutter/material.dart';
import '../theme/app_theme.dart';

class StoppedState extends StatelessWidget {
  final String reason;
  final String lastUpdate;
  final VoidCallback onRetry;
  const StoppedState({super.key, required this.reason, required this.lastUpdate, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(24),
      decoration: BoxDecoration(color: AppColors.surface, borderRadius: BorderRadius.circular(16), border: Border.all(color: AppColors.danger.withOpacity(0.5))),
      child: Column(
        children: [
          const Icon(Icons.warning_amber_rounded, size: 56, color: AppColors.danger),
          const SizedBox(height: 16),
          const Text('الإشارات متوقفة', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          Text(reason, style: const TextStyle(fontSize: 13, color: AppColors.textMuted), textAlign: TextAlign.center),
          const SizedBox(height: 8),
          Text('آخر تحديث: $lastUpdate', style: const TextStyle(fontSize: 12, color: AppColors.textMuted), textAlign: TextAlign.center),
          const SizedBox(height: 16),
          const Text(
            'لا تعتمد على إشارات قديمة. التطبيق لن يعرض إشارات حتى تعود البيانات.',
            style: TextStyle(fontSize: 12, color: AppColors.textMuted),
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 16),
          ElevatedButton(onPressed: onRetry, child: const Text('إعادة المحاولة')),
        ],
      ),
    );
  }
}
