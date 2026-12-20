<?php
// This file defines the capabilities for the Platform Dashboard plugin.

defined('MOODLE_INTERNAL') || die();

$capabilities = array(

    // Capability to view the dashboard
    'local/dashboard:view' => array(
        'captype' => 'read',
        'contextlevel' => CONTEXT_SYSTEM,
        'legacy' => array(
            'manager' => CAP_ALLOW
        )
    ),

    // Capability to manage dashboard settings
    'local/dashboard:manage' => array(
        'captype' => 'write',
        'contextlevel' => CONTEXT_SYSTEM,
        'legacy' => array(
            'manager' => CAP_ALLOW
        )
    ),
);