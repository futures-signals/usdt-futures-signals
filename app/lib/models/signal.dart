import 'dart:convert';

// حالة الإشارة - Enum واحد بيتحكم في شكل الكارت كله
enum SignalStatus {
  active, // نشطة - لسه الدخول مفتوح
  waitingRetest, // تحت المراقبة - مستنية تأكيد 15m
  target1Hit, // وصلت هدف 1
  target2Hit, // وصلت هدف 2
  stopped, // ضربت ستوب
  expired, // انتهى وقتها 4 ساعات من غير تأكيد
  cancelled, // اتلغت - إغلاق تحت الستوب على 1H
}

enum SignalDirection { long, short }

class SignalTarget {
  final double price;
  final double rr; // Risk Reward للهدف ده
  final bool hit;
  SignalTarget({required this.price, required this.rr, required this.hit});

  factory SignalTarget.fromJson(Map<String, dynamic> json) {
    return SignalTarget(
      price: (json['price'] as num).toDouble(),
      rr: (json['rr'] as num?)?.toDouble() ?? 0,
      hit: json['hit'] as bool? ?? false,
    );
  }
}

class SignalModel {
  final String symbol; // BTCUSDT
  final SignalDirection direction;
  final SignalStatus status;
  final double entryLow;
  final double entryHigh;
  final double currentPrice;
  final double stopLoss;
  final List<SignalTarget> targets;
  final double score; // 0-100
  final double confidence; // 0-100
  final double riskReward;
  final String leverage; // مثال: 10x
  final String reason; // جملة واحدة
  final List<String> evidences; // 3-5 أسطر أدلة
  final String invalidation; // شرط الإلغاء
  final String updatedAt; // وقت نسبي
  final String dataSource;
  final Map<String, dynamic> backtest;

  SignalModel({
    required this.symbol,
    required this.direction,
    required this.status,
    required this.entryLow,
    required this.entryHigh,
    required this.currentPrice,
    required this.stopLoss,
    required this.targets,
    required this.score,
    required this.confidence,
    required this.riskReward,
    required this.leverage,
    required this.reason,
    required this.evidences,
    required this.invalidation,
    required this.updatedAt,
    required this.dataSource,
    required this.backtest,
  });

  // تحويل من JSON اللي جاي من GitHub Pages
  factory SignalModel.fromJson(Map<String, dynamic> json) {
    // direction: LONG أو SHORT
    final dirStr = (json['direction'] as String? ?? 'LONG').toUpperCase();
    final direction = dirStr == 'SHORT' ? SignalDirection.short : SignalDirection.long;

    // status: نحول النص لحالة
    final statusStr = (json['status'] as String? ?? 'ACTIVE').toUpperCase();
    SignalStatus status;
    switch (statusStr) {
      case 'WAITING':
      case 'WAITING_FOR_RETEST':
        status = SignalStatus.waitingRetest;
        break;
      case 'TARGET1':
        status = SignalStatus.target1Hit;
        break;
      case 'TARGET2':
        status = SignalStatus.target2Hit;
        break;
      case 'STOPPED':
        status = SignalStatus.stopped;
        break;
      case 'EXPIRED':
        status = SignalStatus.expired;
        break;
      case 'CANCELLED':
        status = SignalStatus.cancelled;
        break;
      default:
        status = SignalStatus.active;
    }

    // entry_zone: [low, high]
    final entryZone = json['entry_zone'] as List<dynamic>? ?? [0, 0];
    final entryLow = (entryZone[0] as num).toDouble();
    final entryHigh = (entryZone[1] as num).toDouble();

    // targets: ممكن تبقى أرقام بس، أو objects
    final rawTargets = json['targets'] as List<dynamic>? ?? [];
    final targets = rawTargets.map((t) {
      if (t is num) {
        return SignalTarget(price: t.toDouble(), rr: 0, hit: false);
      }
      return SignalTarget.fromJson(t as Map<String, dynamic>);
    }).toList();

    // evidences: لو مش موجودة، نبنيها من reason
    final evidences = (json['evidences'] as List<dynamic>?)
            ?.map((e) => e.toString())
            .toList() ??
        [json['reason'] as String? ?? ''];

    return SignalModel(
      symbol: json['symbol'] as String? ?? '',
      direction: direction,
      status: status,
      entryLow: entryLow,
      entryHigh: entryHigh,
      currentPrice: (json['current_price'] as num?)?.toDouble() ?? entryHigh,
      stopLoss: (json['stop_loss'] as num?)?.toDouble() ?? 0,
      targets: targets,
      score: (json['score'] as num?)?.toDouble() ?? 0,
      confidence: (json['confidence'] as num?)?.toDouble() ?? 0,
      riskReward: (json['risk_reward'] as num?)?.toDouble() ?? 0,
      leverage: json['leverage'] as String? ?? '10x',
      reason: json['reason'] as String? ?? '',
      evidences: evidences,
      invalidation: json['invalidation'] as String? ?? '',
      updatedAt: json['updated_at'] as String? ?? '',
      dataSource: json['data_source'] as String? ?? 'bybit-bytick',
      backtest: json['backtest'] as Map<String, dynamic>? ?? {},
    );
  }

  // عرض اسم العملة: BTCUSDT -> BTC/USDT
  String get displaySymbol {
    if (symbol.endsWith('USDT')) {
      return '${symbol.replaceAll('USDT', '')}/USDT';
    }
    return symbol;
  }

  bool get isLong => direction == SignalDirection.long;

  // عدد الأهداف اللي اتحققت: 0/3 - 1/3 - 2/3
  int get hitCount => targets.where((t) => t.hit).length;

  // نسبة التقدم للأهداف
  double get progress => targets.isEmpty ? 0 : hitCount / targets.length;

  // نسبة الدخول: لو السعر الحالي جوه منطقة الدخول، يبقى 100%
  bool get isInEntryZone => currentPrice >= entryLow && currentPrice <= entryHigh;

  // بيانات تجريبية - بتظهر لو فشل تحميل signals.json
  static List<SignalModel> mockSignals() {
    return [
      SignalModel(
        symbol: 'BTCUSDT',
        direction: SignalDirection.long,
        status: SignalStatus.active,
        entryLow: 97400,
        entryHigh: 98100,
        currentPrice: 97850,
        stopLoss: 96200,
        targets: [
          SignalTarget(price: 99500, rr: 1.5, hit: false),
          SignalTarget(price: 101200, rr: 2.5, hit: false),
          SignalTarget(price: 103500, rr: 3.8, hit: false),
        ],
        score: 82,
        confidence: 64,
        riskReward: 2.1,
        leverage: '10x',
        reason: 'كسر قمة 1H + إعادة اختبار على 15m + Funding محايد',
        evidences: [
          'إغلاق شمعة 1H فوق قمة 50 شمعة عند 98,100',
          'حجم الكسر 1.4x متوسط آخر 20 شمعة',
          'RSI 62 - زخم صحي بدون تشبع',
          'إعادة اختبار على 15m عند 97,850',
          'Funding +0.01% - محايد',
        ],
        invalidation: 'يلغى لو أغلقت شمعة 1H تحت 96,200',
        updatedAt: 'منذ 4 دقائق',
        dataSource: 'bybit-bytick',
        backtest: {'profit_factor': 1.38, 'win_rate': 44.1, 'trades': 342},
      ),
      SignalModel(
        symbol: 'SOLUSDT',
        direction: SignalDirection.short,
        status: SignalStatus.waitingRetest,
        entryLow: 182.1,
        entryHigh: 184.0,
        currentPrice: 186.5,
        stopLoss: 188.2,
        targets: [
          SignalTarget(price: 176.5, rr: 1.5, hit: false),
          SignalTarget(price: 172.0, rr: 2.5, hit: false),
          SignalTarget(price: 168.5, rr: 3.5, hit: false),
        ],
        score: 71,
        confidence: 58,
        riskReward: 1.9,
        leverage: '10x',
        reason: 'كسر قاع 1H - مستني إعادة اختبار على 15m',
        evidences: [
          'إغلاق شمعة 1H تحت قاع 50 شمعة عند 184.0',
          'حجم الكسر 1.3x المتوسط',
          'RSI 38 - زخم هابط',
          'مستني إعادة اختبار على 15m',
        ],
        invalidation: 'يلغى لو أغلقت شمعة 1H فوق 188.2',
        updatedAt: 'منذ 12 دقيقة',
        dataSource: 'bybit-bytick',
        backtest: {'profit_factor': 1.31, 'win_rate': 42.8, 'trades': 298},
      ),
      SignalModel(
        symbol: 'ETHUSDT',
        direction: SignalDirection.long,
        status: SignalStatus.expired,
        entryLow: 3420,
        entryHigh: 3450,
        currentPrice: 3520,
        stopLoss: 3380,
        targets: [
          SignalTarget(price: 3520, rr: 1.5, hit: true),
          SignalTarget(price: 3600, rr: 2.5, hit: false),
          SignalTarget(price: 3680, rr: 3.5, hit: false),
        ],
        score: 68,
        confidence: 55,
        riskReward: 1.8,
        leverage: '10x',
        reason: 'كسر قمة 1H - انتهى وقت إعادة الاختبار',
        evidences: ['إغلاق 1H فوق القمة', 'انتهى وقت 4 ساعات من غير تأكيد'],
        invalidation: 'انتهت - السعر طار من غير إعادة اختبار',
        updatedAt: 'منذ ساعتين',
        dataSource: 'bybit-bytick',
        backtest: {'profit_factor': 1.35, 'win_rate': 43.5, 'trades': 310},
      ),
    ];
  }
}
