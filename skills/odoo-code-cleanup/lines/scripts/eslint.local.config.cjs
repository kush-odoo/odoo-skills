// Tier-0 ESLint config for Odoo obsolete-code hunting (flat config, ESLint >= 9.27 for no-unassigned-vars).
// Loaded by run_js_local.sh with `--no-config-lookup -c`. It never touches the repo's own config.
// Enables exactly the checks the repo config leaves off: args:after-used (repo uses args:none), no-useless-assignment,
// no-constant-binary-expression, no-unassigned-vars, no-unused-private-class-members, plus cheap line-level rules.
// no-undef is off on purpose: no globals are needed, so the config has no dependency on node_modules/globals.
module.exports = [
    {
        ignores: ["**/static/lib/**", "**/node_modules/**", "**/*.min.js"],
    },
    {
        files: ["**/*.js", "**/*.mjs"],
        linterOptions: { reportUnusedDisableDirectives: "off" },
        languageOptions: { ecmaVersion: 2024, sourceType: "module" },
        rules: {
            "no-unused-vars": ["warn", { vars: "all", args: "after-used", caughtErrors: "all", ignoreRestSiblings: false }],
            "no-useless-assignment": "warn",
            "no-unassigned-vars": "warn",
            "no-constant-binary-expression": "warn",
            "no-constant-condition": "warn",
            "no-unused-private-class-members": "warn",
            "no-unreachable": "warn",
            "no-self-assign": "warn",
            "no-useless-return": "warn",
            "no-useless-constructor": "warn",
            "no-useless-catch": "warn",
            "no-useless-computed-key": "warn",
            "no-useless-rename": "warn",
            "no-extra-boolean-cast": "warn",
            "no-dupe-else-if": "warn",
            "no-sparse-arrays": "warn",
            "no-unused-labels": "warn",
            "no-empty": "warn",
            "no-console": "warn",
            "no-debugger": "warn",
        },
    },
];
