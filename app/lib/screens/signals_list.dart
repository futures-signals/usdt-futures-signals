import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import '../models/signal.dart';
import '../theme/app_theme.dart';
import '../widgets/signal_card.dart';
import 'signal_detail_screen.dart';

// رابط GitHub Pages - غيره باسم المستخدم والريبو بتاعك
const String SIGNALS_URL = 'https://USERNAME.github.io/crypto-scanner/signals.json';
const String STATUS_URL = 'https://USERNAME.github.io/crypto-scanner/status.json';

class SignalsListScreen extends StatefulWidget {
  const SignalsListScreen({super.key});

  @override
  State<SignalsListScreen> createState() => _SignalsListScreenState();
}

class _SignalsListScreenState extends State<SignalsListScreen> with SingleTickerProviderStateMixin {
  late TabController _tabController;
  List<SignalModel> _allSignals = [];
  List<SignalModel> _activeSignals = [];
  List<SignalModel> _expiredSignals = [];
  bool _isLoading = true;
  bool _isOffline = false;
  bool _isStale = false;
  String _lastUpdate = '';
  String _dataSource = '';
  String _filter = 'الكل'; // الكل - LONG - SHORT - Score > 70

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
    _loadSignals();
  }

  Future<void> _loadSignals() async {
    setState(() {
      _isLoading = true;
      _isOffline = false;
    });
    try {
      // جرب تحمل من GitHub Pages
      final res = await http.get(Uri.parse(SIGNALS_URL)).timeout(const Duration(seconds: 15));
      if (res.statusCode == 200) {
        final data = jsonDecode(res.body) as Map<String, dynamic>;
        final list = data['signals'] as List<dynamic>? ?? [];
        final signals = list.map((e) => SignalModel.fromJson(e as Map<String, dynamic>)).toList();
        // لو الملف فاضي، استخدم بيانات تجريبية عشان الشاشة متبقاش فاضية في أول تشغيل
        if (signals.isEmpty) {
          _useMock('لا توجد إشارات نشطة - عرض بيانات تجريبية للعرض');
        } else {
          _applySignals(signals, data['updated_at'] as String? ?? '', data['data_source'] as String? ?? '');
        }
      } else {
        _useMock('فشل التحميل - HTTP ${res.statusCode} - عرض بيانات تجريبية');
      }
    } catch (e) {
      _useMock('لا يوجد اتصال - عرض بيانات تجريبية');
    }
    // حاول تحمل Status عشان تعرف هل البيانات متوقفة ولا لأ
    try {
      final statusRes = await http.get(Uri.parse(STATUS_URL)).timeout(const Duration(seconds: 10));
      if (statusRes.statusCode == 200) {
        final s = jsonDecode(statusRes.body) as Map<String, dynamic>;
        final health = s['health'] as String? ?? 'OK';
        if (health == 'STALE' || health == 'SOURCE_FAILED') {
          setState(() => _isStale = true);
        }
      }
    } catch (_) {}
  }

  void _useMock(String reason) {
    final mocks = SignalModel.mockSignals();
    _applySignals(mocks, reason, 'mock');
    setState(() => _isOffline = true);
  }

  void _applySignals(List<SignalModel> signals, String updatedAt, String source) {
    setState(() {
      _allSignals = signals;
      _activeSignals = signals.where((s) => s.status == SignalStatus.active || s.status == SignalStatus.waitingRetest || s.status == SignalStatus.target1Hit).toList();
      _expiredSignals = signals.where((s) => s.status == SignalStatus.stopped || s.status == SignalStatus.expired || s.status == SignalStatus.cancelled || s.status == SignalStatus.target2Hit).toList();
      _lastUpdate = updatedAt;
      _dataSource = source;
      _isLoading = false;
    });
  }

  List<SignalModel> _filtered(List<SignalModel> list) {
    if (_filter == 'LONG') return list.where((s) => s.isLong).toList();
    if (_filter == 'SHORT') return list.where((s) => !s.isLong).toList();
    if (_filter == 'Score > 70') return list.where((s) => s.score > 70).toList();
    return list;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('الإشارات'),
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loadSignals),
        ],
        bottom: TabBar(
          controller: _tabController,
          tabs: const [
            Tab(text: 'نشطة'),
            Tab(text: 'منتهية'),
          ],
        ),
      ),
      body: Column(
        children: [
          // شريط حداثة البيانات + حالة السوق - دائماً ظاهر
          _buildFreshnessBar(),
          // شريط الأداء - Profit Factor + Win Rate
          _buildPerformanceBar(),
          // الفلاتر
          _buildFilters(),
          // القائمة
          Expanded(
            child: _isLoading
                ? const Center(child: CircularProgressIndicator(color: AppColors.buttonYellow))
                : TabBarView(
                    controller: _tabController,
                    children: [
                      _buildList(_filtered(_activeSignals), 'لا توجد إشارات نشطة الآن'),
                      _buildList(_filtered(_expiredSignals), 'لا توجد إشارات منتهية'),
                    ],
                  ),
          ),
          // عبارة دائمة: نتائج محاكاة - ممنوع تتشال
          _buildSimulationFooter(),
        ],
      ),
    );
  }

  Widget _buildFreshnessBar() {
    Color bg = AppColors.surface2;
    String text = 'آخر تحديث: $_lastUpdate - المصدر: $_dataSource';
    if (_isOffline) {
      bg = AppColors.warning.withOpacity(0.15);
      text = 'وضع تجريبي - لا يوجد اتصال - بيانات تجريبية للعرض فقط';
    }
    if (_isStale) {
      bg = AppColors.danger.withOpacity(0.15);
      text = 'الإشارات متوقفة - آخر تحديث قديم - لا تعتمد عليها';
    }
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      color: bg,
      child: Text(
        text,
        style: const TextStyle(fontSize: 12, color: AppColors.textPrimary),
        textAlign: TextAlign.center,
      ),
    );
  }

  Widget _buildPerformanceBar() {
    // أرقام من الباكتيست - مش نتائج حقيقية
    return Container(
      margin: const EdgeInsets.all(16),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        children: [
          _perfItem('Profit Factor', '1.38'),
          _perfItem('Win Rate', '44%'),
          _perfItem('Max Drawdown', '-24%'),
          const Spacer(),
          const Icon(Icons.info_outline, color: AppColors.info, size: 18),
        ],
      ),
    );
  }

  Widget _perfItem(String label, String value) {
    return Padding(
      padding: const EdgeInsets.only(left: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(fontSize: 11, color: AppColors.textMuted)),
          const SizedBox(height: 2),
          Directionality(
            textDirection: TextDirection.ltr,
            child: Text(
              value,
              style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800, color: AppColors.textPrimary),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildFilters() {
    final filters = ['الكل', 'LONG', 'SHORT', 'Score > 70'];
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      child: Row(
        children: filters.map((f) {
          final selected = _filter == f;
          return Padding(
            padding: const EdgeInsets.only(left: 8),
            child: ChoiceChip(
              label: Text(f),
              selected: selected,
              onSelected: (_) => setState(() => _filter = f),
              selectedColor: AppColors.buttonYellow,
              backgroundColor: AppColors.surface2,
              labelStyle: TextStyle(
                color: selected ? AppColors.buttonText : AppColors.textPrimary,
                fontWeight: FontWeight.w700,
              ),
              side: const BorderSide(color: AppColors.border),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(999)),
            ),
          );
        }).toList(),
      ),
    );
  }

  Widget _buildList(List<SignalModel> list, String emptyText) {
    if (list.isEmpty) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.search_off, size: 48, color: AppColors.textMuted),
            const SizedBox(height: 12),
            Text(emptyText, style: const TextStyle(color: AppColors.textMuted)),
            const SizedBox(height: 8),
            const Text(
              'لا توجد فرص واضحة أفضل من عدم التداول',
              style: TextStyle(fontSize: 12, color: AppColors.textMuted),
            ),
          ],
        ),
      );
    }
    return RefreshIndicator(
      color: AppColors.buttonYellow,
      onRefresh: _loadSignals,
      child: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: list.length,
        separatorBuilder: (_, __) => const SizedBox(height: 12),
        itemBuilder: (context, i) {
          final s = list[i];
          return SignalCard(
            signal: s,
            onTap: () {
              Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => SignalDetailScreen(signal: s)),
              );
            },
          );
        },
      ),
    );
  }

  Widget _buildSimulationFooter() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      color: AppColors.surface2,
      child: const Text(
        'نتائج محاكاة (Backtest) على بيانات تاريخية - ليست نتائج حقيقية ولا ضمان لأداء مستقبلي. التطبيق لا ينفذ صفقات.',
        style: TextStyle(fontSize: 11, color: AppColors.textMuted),
        textAlign: TextAlign.center,
      ),
    );
  }
}
