<?php
// This file contains helper functions for the Moodle Platform Dashboard plugin.

defined('MOODLE_INTERNAL') || die();

/**
 * Get dashboard data.
 *
 * @return array
 */
function local_dashboard_get_dashboard_data() {
    global $CFG;
    require_once($CFG->dirroot . '/local/dashboard/classes/dashboard_data_provider.php');

    $dataprovider = new \local_dashboard\dashboard_data_provider();
    return $dataprovider->get_dashboard_data();
}

/**
 * Whether a dashboard metric should be shown.
 *
 * @param string $setting
 * @return bool
 */
function local_dashboard_metric_enabled($setting) {
    $value = get_config('local_dashboard', $setting);
    return $value === false || (string) $value === '1';
}

/**
 * Format a dashboard number for display.
 *
 * @param mixed $value
 * @param int $decimals
 * @return string
 */
function local_dashboard_format_number($value, $decimals = 0) {
    if (is_array($value) && isset($value['error'])) {
        return get_string('error');
    }
    if (!is_numeric($value)) {
        return get_string('no_data', 'local_dashboard');
    }
    return format_float((float) $value, $decimals, true);
}

/**
 * Build a Gaussian KDE SVG for course grades.
 *
 * @param array $grades
 * @return string
 */
function local_dashboard_render_grade_kde(array $grades) {
    if (empty($grades)) {
        return html_writer::div(get_string('no_data', 'local_dashboard'), 'local-dashboard-empty');
    }

    $n = count($grades);
    $mean = array_sum($grades) / $n;
    $variance = 0.0;
    foreach ($grades as $grade) {
        $variance += ($grade - $mean) ** 2;
    }
    $stddev = sqrt($variance / max(1, $n - 1));
    $bandwidth = 1.06 * max($stddev, 1.0) * ($n ** -0.2);
    $bandwidth = max($bandwidth, 1.5);

    $points = [];
    $maxdensity = 0.0;
    for ($x = 0; $x <= 100; $x++) {
        $density = 0.0;
        foreach ($grades as $grade) {
            $z = ($x - $grade) / $bandwidth;
            $density += exp(-0.5 * $z * $z);
        }
        $density /= ($n * $bandwidth * sqrt(2 * M_PI));
        $points[$x] = $density;
        $maxdensity = max($maxdensity, $density);
    }
    if ($maxdensity <= 0) {
        $maxdensity = 1;
    }

    $width = 760;
    $height = 380;
    $padleft = 48;
    $padright = 16;
    $padtop = 16;
    $padbottom = 40;
    $plotwidth = $width - $padleft - $padright;
    $plotheight = $height - $padtop - $padbottom;

    $coords = [];
    foreach ($points as $x => $density) {
        $px = $padleft + ($x / 100) * $plotwidth;
        $py = $padtop + $plotheight - (($density / $maxdensity) * $plotheight);
        $coords[] = round($px, 2) . ',' . round($py, 2);
    }

    $baseline = $padtop + $plotheight;
    $area = $padleft . ',' . $baseline . ' ' . implode(' ', $coords) . ' ' . ($padleft + $plotwidth) . ',' . $baseline;
    $line = implode(' ', $coords);

    $ticks = '';
    foreach ([0, 20, 40, 60, 80, 100] as $tick) {
        $tx = $padleft + ($tick / 100) * $plotwidth;
        $ticks .= '<line x1="' . $tx . '" y1="' . $baseline . '" x2="' . $tx . '" y2="' . ($baseline + 4) . '" stroke="currentColor" opacity="0.55" />';
        $ticks .= '<text x="' . $tx . '" y="' . ($baseline + 20) . '" text-anchor="middle" font-size="11" fill="currentColor">' . $tick . '</text>';
    }

    $svg = '<svg class="local-dashboard-kde" viewBox="0 0 ' . $width . ' ' . $height . '" preserveAspectRatio="xMidYMid meet" role="img" aria-label="' .
        s(get_string('grade_distribution', 'local_dashboard')) . '">';
    $svg .= '<line x1="' . $padleft . '" y1="' . $padtop . '" x2="' . $padleft . '" y2="' . $baseline . '" stroke="currentColor" opacity="0.45" />';
    $svg .= '<line x1="' . $padleft . '" y1="' . $baseline . '" x2="' . ($padleft + $plotwidth) . '" y2="' . $baseline . '" stroke="currentColor" opacity="0.45" />';
    $svg .= '<polygon points="' . $area . '" fill="rgba(13, 110, 253, 0.18)" />';
    $svg .= '<polyline points="' . $line . '" fill="none" stroke="#0d6efd" stroke-width="2.5" />';
    $svg .= $ticks;
    $svg .= '<text x="' . ($padleft + $plotwidth / 2) . '" y="' . ($height - 6) . '" text-anchor="middle" font-size="12" fill="currentColor">' .
        s(get_string('gradeaxis', 'local_dashboard')) . '</text>';
    $svg .= '</svg>';

    return $svg;
}

/**
 * Build heatmap template data from weekday/hour activity counts.
 *
 * MariaDB DAYOFWEEK(): 1 = Sunday ... 7 = Saturday.
 *
 * @param array $records
 * @return array
 */
function local_dashboard_build_heatmap($records) {
    $counts = [];
    $max = 0;
    if (is_array($records)) {
        foreach ($records as $record) {
            if (!is_object($record)) {
                continue;
            }
            $day = (int) $record->day_of_week;
            $hour = (int) $record->hour_of_day;
            $count = (int) $record->activity_count;
            $counts[$day][$hour] = $count;
            $max = max($max, $count);
        }
    }

    // Display Monday-Sunday on the x axis.
    $dayorder = [2, 3, 4, 5, 6, 7, 1];
    $daylabels = [
        2 => get_string('monday', 'local_dashboard'),
        3 => get_string('tuesday', 'local_dashboard'),
        4 => get_string('wednesday', 'local_dashboard'),
        5 => get_string('thursday', 'local_dashboard'),
        6 => get_string('friday', 'local_dashboard'),
        7 => get_string('saturday', 'local_dashboard'),
        1 => get_string('sunday', 'local_dashboard'),
    ];

    $columns = [];
    foreach ($dayorder as $day) {
        $columns[] = ['label' => $daylabels[$day]];
    }

    $rows = [];
    for ($hour = 0; $hour <= 23; $hour++) {
        $cells = [];
        foreach ($dayorder as $day) {
            $count = $counts[$day][$hour] ?? 0;
            $intensity = $max > 0 ? $count / $max : 0;
            $cells[] = [
                'count' => $count,
                'intensity' => round($intensity, 3),
                'title' => $daylabels[$day] . ' ' . sprintf('%02d:00', $hour) . ': ' . $count,
                'background' => local_dashboard_heatmap_colour($intensity),
            ];
        }
        $rows[] = [
            'hour' => sprintf('%02d', $hour),
            'cells' => $cells,
        ];
    }

    return [
        'columns' => $columns,
        'rows' => $rows,
        'hasdata' => $max > 0,
    ];
}

/**
 * Convert heatmap intensity to a blue colour.
 *
 * @param float $intensity
 * @return string
 */
function local_dashboard_heatmap_colour($intensity) {
    $intensity = max(0, min(1, (float) $intensity));
    $start = [232, 241, 251];
    $end = [11, 92, 173];
    $rgb = [];
    for ($i = 0; $i < 3; $i++) {
        $rgb[] = (int) round($start[$i] + ($end[$i] - $start[$i]) * $intensity);
    }
    return 'rgb(' . implode(', ', $rgb) . ')';
}
