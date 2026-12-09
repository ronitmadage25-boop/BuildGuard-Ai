double parseDecimal(dynamic value) {
  if (value == null) return 0;
  if (value is num) return value.toDouble();
  return double.tryParse(value.toString()) ?? 0;
}

String _formatIndianInt(int number) {
  final negative = number < 0;
  final digits = number.abs().toString();
  
  if (digits.length <= 3) {
    return '${negative ? '-' : ''}$digits';
  }
  final lastThree = digits.substring(digits.length - 3);
  var remaining = digits.substring(0, digits.length - 3);
  final chunks = <String>[];
  while (remaining.length > 2) {
    chunks.insert(0, remaining.substring(remaining.length - 2));
    remaining = remaining.substring(0, remaining.length - 2);
  }
  if (remaining.isNotEmpty) {
    chunks.insert(0, remaining);
  }
  return '${negative ? '-' : ''}${chunks.join(',')},$lastThree';
}

String formatINR(dynamic value, {int? decimals}) {
  final numVal = parseDecimal(value);
  final effectiveDecimals =
      decimals ?? ((numVal - numVal.truncateToDouble()).abs() < 0.005 ? 0 : 2);
  if (effectiveDecimals == 0) {
    return '₹${_formatIndianInt(numVal.round())}';
  }
  final negative = numVal < 0;
  final fixed = numVal.abs().toStringAsFixed(effectiveDecimals);
  final parts = fixed.split('.');
  final intPart = int.tryParse(parts[0]) ?? 0;
  return '${negative ? '-' : ''}₹${_formatIndianInt(intPart)}.${parts[1]}';
}

String formatINRCompact(dynamic value) {
  final numVal = parseDecimal(value);
  final absVal = numVal.abs();
  final sign = numVal < 0 ? '-' : '';
  if (absVal >= 10000000) {
    return '$sign₹${(absVal / 10000000).toStringAsFixed(2)} Cr';
  }
  if (absVal >= 100000) {
    return '$sign₹${(absVal / 100000).toStringAsFixed(2)} Lakh';
  }
  return formatINR(numVal);
}

String formatDate(String? iso) {
  if (iso == null || iso.isEmpty) return '—';
  final dt = DateTime.tryParse(iso)?.toLocal();
  if (dt == null) return iso;
  const months = [
    'Jan',
    'Feb',
    'Mar',
    'Apr',
    'May',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Oct',
    'Nov',
    'Dec',
  ];
  final day = dt.day.toString().padLeft(2, '0');
  return '$day ${months[dt.month - 1]} ${dt.year}';
}

String formatDateTime(String? iso) {
  if (iso == null || iso.isEmpty) return '—';
  final dt = DateTime.tryParse(iso)?.toLocal();
  if (dt == null) return iso;
  final hh = dt.hour.toString().padLeft(2, '0');
  final mm = dt.minute.toString().padLeft(2, '0');
  return '${formatDate(iso)}, $hh:$mm';
}

({String label, bool isExpired, bool isUrgent}) formatReservationCountdown(
  String? iso,
) {
  if (iso == null || iso.isEmpty) {
    return (label: 'No expiry set', isExpired: false, isUrgent: false);
  }
  final dt = DateTime.tryParse(iso);
  if (dt == null) {
    return (label: iso, isExpired: false, isUrgent: false);
  }
  final diff = dt.toUtc().difference(DateTime.now().toUtc());
  if (diff.isNegative || diff.inMinutes <= 0) {
    return (label: 'Expired', isExpired: true, isUrgent: true);
  }
  if (diff.inHours >= 24) {
    final days = diff.inHours ~/ 24;
    final remHours = diff.inHours % 24;
    return (
      label: '${days}d ${remHours}h remaining',
      isExpired: false,
      isUrgent: false,
    );
  }
  final remMins = diff.inMinutes % 60;
  return (
    label: '${diff.inHours}h ${remMins}m remaining',
    isExpired: false,
    isUrgent: diff.inHours < 6,
  );
}

String formatStatusLabel(String status) {
  return status
      .toLowerCase()
      .split('_')
      .map((s) => s.isEmpty ? s : '${s[0].toUpperCase()}${s.substring(1)}')
      .join(' ');
}

String formatDurationSeconds(int? seconds) {
  if (seconds == null || seconds < 0) return '00:00';
  final hrs = seconds ~/ 3600;
  final mins = (seconds % 3600) ~/ 60;
  final secs = seconds % 60;
  final mm = mins.toString().padLeft(2, '0');
  final ss = secs.toString().padLeft(2, '0');
  if (hrs > 0) {
    return '${hrs.toString().padLeft(2, '0')}:$mm:$ss';
  }
  return '$mm:$ss';
}

String formatCallProgressLabel(String status) {
  return switch (status) {
    'INITIATED' => 'Initiating call',
    'QUEUED' => 'Waiting for salesperson pickup',
    'RINGING' => 'Waiting / ringing',
    'SALESPERSON_ANSWERED' => 'Connecting customer',
    'IN_PROGRESS' => 'Connected',
    'COMPLETED' => 'Completed',
    'NO_ANSWER' => 'No answer',
    'BUSY' => 'Busy',
    'FAILED' => 'Failed',
    'CANCELED' => 'Canceled',
    _ => formatStatusLabel(status),
  };
}

String formatBytesCompact(int? bytes) {
  if (bytes == null || bytes <= 0) return '—';
  if (bytes < 1024) return '$bytes B';
  if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
  return '${(bytes / (1024 * 1024)).toStringAsFixed(2)} MB';
}

String formatPipelineStatusLabel(String status) {
  return switch (status) {
    'NOT_STARTED' => 'Awaiting Analysis',
    'QUEUED' => 'Queued for Analysis',
    'PROCESSING' => 'Analyzing Conversation',
    'COMPLETED' => 'Analysis Complete',
    'COMPLETED_WITH_WARNINGS' => 'Completed with Warnings',
    'NEEDS_ADMIN_INPUT' => 'Requires Your Attention',
    'FAILED' => 'Analysis Failed',
    'CANCELLED' => 'Cancelled',
    _ => formatStatusLabel(status),
  };
}

String formatCallingProviderLabel(String provider) {
  return switch (provider) {
    'MOCK' => 'Test Simulation',
    'AUTHORIZED_DEVICE_SIM' => 'Business SIM Calling',
    'EXOTEL' => 'Cloud Telephony',
    _ => formatStatusLabel(provider),
  };
}
