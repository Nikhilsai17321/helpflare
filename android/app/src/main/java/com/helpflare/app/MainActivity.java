package com.helpflare.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputFilter;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.ArrayAdapter;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.CookieHandler;
import java.net.CookieManager;
import java.net.CookiePolicy;
import java.net.URL;
import java.nio.charset.StandardCharsets;

public final class MainActivity extends Activity {
    private static final int INK = Color.rgb(24, 39, 34);
    private static final int GREEN = Color.rgb(40, 123, 88);
    private static final int MUTED = Color.rgb(104, 122, 112);
    private static final int LINE = Color.rgb(226, 233, 226);

    private EditText situationInput;
    private EditText regionInput;
    private Spinner postMatricStudent;
    private Spinner welfareCategory;
    private Spinner residenceType;
    private Spinner annualIncomeBand;
    private Spinner epassExcluded;
    private Spinner applicationType;
    private Spinner renewalRequirements;
    private Spinner bplCard;
    private Spinner cheyuthaCoverage;
    private Spinner ownsPuccaHouse;
    private Spinner priorHousingBenefit;
    private Button searchButton;
    private TextView statusText;
    private LinearLayout results;
    private Button authSubmitButton;
    private String csrfToken = "";
    private boolean creatingAccount = true;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(Color.rgb(246, 248, 244));
        getWindow().setNavigationBarColor(Color.rgb(246, 248, 244));
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        CookieHandler.setDefault(new CookieManager(null, CookiePolicy.ACCEPT_ALL));
        setContentView(buildLoginScreen());
        authSubmitButton.setEnabled(false);
        new Thread(() -> {
            try {
                JSONObject state = requestJson("/api/auth/session", "GET", null);
                runOnUiThread(() -> {
                    if (state.optBoolean("authenticated")) setContentView(buildScreen());
                    else authSubmitButton.setEnabled(true);
                });
            } catch (Exception error) {
                runOnUiThread(() -> {
                    statusText.setText("Could not connect. Check the server, then try again.");
                    authSubmitButton.setEnabled(true);
                });
            }
        }).start();
    }

    private View buildLoginScreen() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(Color.rgb(246, 248, 244));
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(24), dp(34), dp(24), dp(30));
        scroll.addView(page);
        page.addView(label("H  HelpFlare", 20, INK, true));
        page.addView(label("Sign in to find support pathways that may fit your situation.", 15, MUTED, false), topMargin(dp(28)));
        LinearLayout form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        form.setPadding(dp(18), dp(18), dp(18), dp(18));
        form.setBackground(round(Color.WHITE, 18));
        page.addView(form, topMargin(dp(18)));
        form.addView(label("USERNAME", 11, GREEN, true));
        EditText username = new EditText(this);
        username.setSingleLine(true);
        username.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        username.setFilters(new InputFilter[]{new InputFilter.LengthFilter(32)});
        username.setHint("3–32 letters, numbers, . _ -");
        form.addView(username, topMargin(dp(6)));
        form.addView(label("PASSWORD", 11, GREEN, true), topMargin(dp(12)));
        EditText password = new EditText(this);
        password.setSingleLine(true);
        password.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        password.setFilters(new InputFilter[]{new InputFilter.LengthFilter(128)});
        password.setHint("At least 12 characters");
        form.addView(password, topMargin(dp(6)));
        statusText = label("Create an account to continue. Password reset is not available in this project.", 12, MUTED, false);
        form.addView(statusText, topMargin(dp(10)));
        authSubmitButton = new Button(this);
        authSubmitButton.setText("Create account");
        authSubmitButton.setAllCaps(false);
        authSubmitButton.setTextColor(Color.WHITE);
        authSubmitButton.setBackground(round(GREEN, 10));
        form.addView(authSubmitButton, topMargin(dp(10)));
        Button toggle = new Button(this);
        toggle.setText("Already have an account? Sign in");
        toggle.setAllCaps(false);
        form.addView(toggle, topMargin(dp(4)));
        toggle.setOnClickListener(view -> {
            creatingAccount = !creatingAccount;
            authSubmitButton.setText(creatingAccount ? "Create account" : "Sign in");
            toggle.setText(creatingAccount ? "Already have an account? Sign in" : "New to HelpFlare? Create account");
            statusText.setText(creatingAccount ? "Choose a username. Password reset is not available in this project." : "Enter your username and password.");
        });
        authSubmitButton.setOnClickListener(view -> {
            String userValue = username.getText().toString().trim();
            String passwordValue = password.getText().toString();
            if (userValue.length() < 3 || (creatingAccount && passwordValue.length() < 12)) {
                statusText.setText(creatingAccount ? "Use a valid username and a password of at least 12 characters." : "Enter your username and password.");
                return;
            }
            authSubmitButton.setEnabled(false);
            statusText.setText(creatingAccount ? "Creating account…" : "Signing in…");
            new Thread(() -> {
                try {
                    if (csrfToken.isEmpty()) {
                        JSONObject state = requestJson("/api/auth/session", "GET", null);
                        if (state.optBoolean("authenticated")) {
                            runOnUiThread(() -> setContentView(buildScreen()));
                            return;
                        }
                    }
                    JSONObject body = new JSONObject();
                    body.put("username", userValue);
                    body.put("password", passwordValue);
                    requestJson("/api/auth/" + (creatingAccount ? "register" : "login"), "POST", body);
                    runOnUiThread(() -> setContentView(buildScreen()));
                } catch (Exception error) {
                    String message = error.getMessage();
                    runOnUiThread(() -> {
                        statusText.setText(message == null ? "Could not sign in. Try again." : message);
                        authSubmitButton.setEnabled(true);
                    });
                }
            }).start();
        });
        return scroll;
    }

    private View buildScreen() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(Color.rgb(246, 248, 244));
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(22), dp(22), dp(22), dp(30));
        scroll.addView(page);

        LinearLayout brand = new LinearLayout(this);
        brand.setGravity(Gravity.CENTER_VERTICAL);
        TextView mark = label("H", 18, Color.WHITE, true);
        mark.setGravity(Gravity.CENTER);
        mark.setBackground(round(GREEN, 12));
        brand.addView(mark, new LinearLayout.LayoutParams(dp(36), dp(36)));
        TextView brandName = label("HelpFlare", 19, INK, true);
        LinearLayout.LayoutParams brandTextParams = new LinearLayout.LayoutParams(-2, -2);
        brandTextParams.leftMargin = dp(10);
        brand.addView(brandName, brandTextParams);
        page.addView(brand);
        TextView eyebrow = label("SUPPORT DISCOVERY, MADE HUMAN", 11, GREEN, true);
        LinearLayout.LayoutParams eyebrowParams = new LinearLayout.LayoutParams(-2, -2);
        eyebrowParams.topMargin = dp(34);
        page.addView(eyebrow, eyebrowParams);
        TextView title = label("Start with what’s happening in your life.", 32, INK, true);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(-1, -2);
        titleParams.topMargin = dp(8);
        page.addView(title, titleParams);
        TextView intro = label("Describe your situation in everyday words. We’ll show support records that may be relevant and explain why they matched.", 15, MUTED, false);
        LinearLayout.LayoutParams introParams = new LinearLayout.LayoutParams(-1, -2);
        introParams.topMargin = dp(12);
        page.addView(intro, introParams);

        LinearLayout form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        form.setPadding(dp(18), dp(18), dp(18), dp(18));
        form.setBackground(round(Color.WHITE, 18));
        LinearLayout.LayoutParams formParams = new LinearLayout.LayoutParams(-1, -2);
        formParams.topMargin = dp(24);
        page.addView(form, formParams);

        form.addView(label("WHAT KIND OF HELP DO YOU NEED?", 11, GREEN, true));
        situationInput = new EditText(this);
        situationInput.setGravity(Gravity.TOP | Gravity.START);
        situationInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        situationInput.setFilters(new InputFilter[]{new InputFilter.LengthFilter(1200)});
        situationInput.setImeOptions(EditorInfo.IME_FLAG_NO_EXTRACT_UI);
        situationInput.setMaxLines(6);
        situationInput.setMinLines(4);
        situationInput.setMaxEms(40);
        situationInput.setHint("For example: I am a student and cannot afford my college fees.");
        situationInput.setTextSize(15);
        situationInput.setPadding(dp(12), dp(11), dp(12), dp(11));
        situationInput.setBackground(round(Color.rgb(252, 253, 251), 10));
        LinearLayout.LayoutParams situationParams = new LinearLayout.LayoutParams(-1, -2);
        situationParams.topMargin = dp(8);
        form.addView(situationInput, situationParams);

        TextView privateNote = label("Don’t include names or private details. Your description and optional answers are not saved.", 11, MUTED, false);
        LinearLayout.LayoutParams noteParams = new LinearLayout.LayoutParams(-1, -2);
        noteParams.topMargin = dp(7);
        form.addView(privateNote, noteParams);
        form.addView(label("YOUR REGION (OPTIONAL)", 11, GREEN, true), topMargin(dp(17)));
        regionInput = new EditText(this);
        regionInput.setSingleLine(true);
        regionInput.setFilters(new InputFilter[]{new InputFilter.LengthFilter(100)});
        regionInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
        regionInput.setHint("State for local support, e.g. Telangana");
        regionInput.setTextSize(15);
        regionInput.setPadding(dp(12), dp(11), dp(12), dp(11));
        regionInput.setBackground(round(Color.rgb(252, 253, 251), 10));
        form.addView(regionInput, topMargin(dp(8)));
        TextView regionNote = label("Without a region, support from any listed area may appear. Check the location details.", 11, MUTED, false);
        form.addView(regionNote, topMargin(dp(5)));

        form.addView(label("TRY A SAMPLE", 11, GREEN, true), topMargin(dp(14)));
        android.widget.HorizontalScrollView sampleScroll = new android.widget.HorizontalScrollView(this);
        sampleScroll.setHorizontalScrollBarEnabled(false);
        LinearLayout sampleRow = new LinearLayout(this);
        sampleRow.setOrientation(LinearLayout.HORIZONTAL);
        sampleScroll.addView(sampleRow, new android.widget.HorizontalScrollView.LayoutParams(-2, -2));
        String[][] samples = {
                {"College fees", "I am a student and cannot afford my college fees."},
                {"College scholarship", "I need a scholarship for college."},
                {"Health coverage", "I need health coverage for hospital treatment."},
                {"Housing support", "I need affordable urban housing support."},
                {"Job and resume", "I need help finding a job and improving my resume."}
        };
        for (String[] sample : samples) {
            Button sampleButton = new Button(this);
            sampleButton.setText(sample[0]);
            sampleButton.setTextColor(GREEN);
            sampleButton.setTextSize(11);
            sampleButton.setAllCaps(false);
            sampleButton.setMinHeight(dp(38));
            sampleButton.setBackground(round(Color.rgb(237, 244, 237), 10));
            LinearLayout.LayoutParams sampleParams = new LinearLayout.LayoutParams(-2, -2);
            sampleParams.rightMargin = dp(8);
            sampleRow.addView(sampleButton, sampleParams);
            sampleButton.setOnClickListener(view -> {
                situationInput.setText(sample[1]);
                regionInput.setText("Telangana");
                situationInput.setSelection(situationInput.length());
            });
        }
        form.addView(sampleScroll, topMargin(dp(4)));

        Button screeningToggle = new Button(this);
        screeningToggle.setText("Optional eligibility questions  +");
        screeningToggle.setTextColor(GREEN);
        screeningToggle.setTextSize(12);
        screeningToggle.setAllCaps(false);
        screeningToggle.setBackground(round(Color.rgb(246, 249, 244), 10));
        form.addView(screeningToggle, topMargin(dp(14)));

        LinearLayout screeningPanel = new LinearLayout(this);
        screeningPanel.setOrientation(LinearLayout.VERTICAL);
        screeningPanel.setPadding(dp(10), dp(5), dp(10), dp(10));
        screeningPanel.setVisibility(View.GONE);
        form.addView(screeningPanel);
        screeningPanel.addView(label("Skip anything you’re unsure about. Answers are used for this request only and aren’t saved.", 11, MUTED, false));
        postMatricStudent = addSelect(screeningPanel, "Enrolled in a post-matric course?", "Not sure / skip", "Yes", "No");
        welfareCategory = addSelect(screeningPanel, "ePASS welfare category", "Not sure / skip", "SC", "ST", "BC", "EBC", "Minority", "Disabled Welfare", "Other");
        residenceType = addSelect(screeningPanel, "Residence type", "Not sure / skip", "Urban", "Rural");
        annualIncomeBand = addSelect(screeningPanel, "Annual family income range (or parental income for Disabled Welfare)", "Not sure / skip", "Up to ₹1 lakh", "₹1–1.5 lakh", "₹1.5–2 lakh", "₹2–2.5 lakh", "₹2.5–3 lakh", "₹3–6 lakh", "₹6–9 lakh", "Above ₹9 lakh");
        epassExcluded = addSelect(screeningPanel, "Is your ePASS course or admission type excluded?", "Not sure / skip", "No", "Yes");
        applicationType = addSelect(screeningPanel, "ePASS application type", "Not sure / skip", "Fresh", "Renewal");
        renewalRequirements = addSelect(screeningPanel, "For renewal, attendance and promotion requirements met?", "Not sure / skip", "Yes", "No");
        bplCard = addSelect(screeningPanel, "Do you have a BPL card?", "Not sure / skip", "Yes", "No");
        cheyuthaCoverage = addSelect(screeningPanel, "Has the Trust or hospital confirmed the treatment package and hospital?", "Not sure / skip", "Yes", "No");
        ownsPuccaHouse = addSelect(screeningPanel, "Does anyone in your family own a pucca house anywhere in India?", "Not sure / skip", "No", "Yes");
        priorHousingBenefit = addSelect(screeningPanel, "Has anyone in your family received a benefit from a government housing scheme in the last 20 years?", "Not sure / skip", "No", "Yes");
        screeningToggle.setOnClickListener(view -> {
            boolean expand = screeningPanel.getVisibility() != View.VISIBLE;
            screeningPanel.setVisibility(expand ? View.VISIBLE : View.GONE);
            screeningToggle.setText(expand ? "Hide eligibility questions  −" : "Optional eligibility questions  +");
        });

        searchButton = new Button(this);
        searchButton.setText("Find possible support  ↗");
        searchButton.setTextColor(Color.WHITE);
        searchButton.setTextSize(14);
        searchButton.setAllCaps(false);
        searchButton.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        searchButton.setBackground(round(GREEN, 10));
        form.addView(searchButton, topMargin(dp(17)));
        searchButton.setOnClickListener(view -> search());
        situationInput.setOnEditorActionListener((view, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_SEARCH) {
                search();
                return true;
            }
            return false;
        });

        statusText = label("Matching needs are only a starting point. Confirm current rules with an official source.", 12, MUTED, false);
        LinearLayout.LayoutParams statusParams = new LinearLayout.LayoutParams(-1, -2);
        statusParams.topMargin = dp(20);
        page.addView(statusText, statusParams);
        results = new LinearLayout(this);
        results.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams resultsParams = new LinearLayout.LayoutParams(-1, -2);
        resultsParams.topMargin = dp(10);
        page.addView(results, resultsParams);
        Button logout = new Button(this);
        logout.setText("Sign out");
        logout.setAllCaps(false);
        page.addView(logout, topMargin(dp(20)));
        logout.setOnClickListener(view -> new Thread(() -> {
            try {
                requestJson("/api/auth/logout", "POST", new JSONObject());
                CookieHandler.setDefault(new CookieManager(null, CookiePolicy.ACCEPT_ALL));
                runOnUiThread(() -> setContentView(buildLoginScreen()));
            } catch (Exception error) {
                runOnUiThread(() -> statusText.setText("Could not sign out. Try again."));
            }
        }).start());
        return scroll;
    }

    private void search() {
        String situation = situationInput.getText().toString().trim();
        String region = regionInput.getText().toString().trim();
        if (situation.length() < 3) {
            statusText.setText("Describe your situation in at least 3 characters.");
            situationInput.requestFocus();
            return;
        }
        if (BuildConfig.API_BASE_URL.isEmpty()) {
            statusText.setText("Set a deployed HTTPS API URL to use the release app.");
            return;
        }
        searchButton.setEnabled(false);
        statusText.setText("Looking for possible support…");
        new Thread(() -> {
            try {
                JSONObject body = new JSONObject();
                body.put("situation", situation);
                body.put("region", region);
                body.put("eligibility_answers", eligibilityAnswers());
                JSONObject response = requestJson("/api/recommendations", "POST", body);
                JSONArray matches = response.optJSONArray("matches");
                runOnUiThread(() -> showResults(matches == null ? new JSONArray() : matches));
            } catch (Exception error) {
                String message = error.getMessage();
                runOnUiThread(() -> statusText.setText(message == null ? "Could not reach HelpFlare. Check the server connection and try again." : message));
            } finally {
                runOnUiThread(() -> searchButton.setEnabled(true));
            }
        }).start();
    }

    private void showResults(JSONArray matches) {
        results.removeAllViews();
        if (matches.length() == 0) {
            statusText.setText("No support records matched. For local support, include your state, then try again.");
            return;
        }
        statusText.setText(matches.length() + " possible support lead" + (matches.length() == 1 ? "" : "s") + ". Ordered by keyword overlap, not a probability or eligibility decision; check each official source.");
        for (int index = 0; index < matches.length(); index++) {
            JSONObject match = matches.optJSONObject(index);
            if (match != null) addCard(match);
        }
    }

    private void addCard(JSONObject match) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(15), dp(16), dp(15));
        card.setBackground(round(Color.WHITE, 15));
        LinearLayout.LayoutParams cardParams = new LinearLayout.LayoutParams(-1, -2);
        cardParams.bottomMargin = dp(12);
        results.addView(card, cardParams);

        card.addView(label(match.optString("name"), 17, INK, true));
        card.addView(label(match.optString("category"), 11, GREEN, true), topMargin(dp(4)));
        if (match.optBoolean("is_demo")) card.addView(label("ILLUSTRATIVE EXAMPLE — NOT A REAL BENEFIT", 10, Color.rgb(135, 94, 31), true), topMargin(dp(9)));
        card.addView(label(match.optString("description"), 13, MUTED, false), topMargin(dp(9)));
        addList(card, "Available in", match.optJSONArray("regions"));
        addList(card, "Matching needs", match.optJSONArray("matched_needs"));
        addEligibilityScreening(card, match.optJSONObject("eligibility_screening"));
        addList(card, "What to confirm", match.optJSONArray("eligibility_checks"));
        addList(card, "Documents to check", match.optJSONArray("documents"));
        String deadline = match.optString("deadline_notes", "");
        if (!deadline.isEmpty()) {
            card.addView(label("Deadline information", 11, INK, true), topMargin(dp(9)));
            card.addView(label(deadline, 11, MUTED, false), topMargin(dp(3)));
        }
        addList(card, "How to proceed", match.optJSONArray("application_steps"));

        String source = match.optString("source_url", "");
        if (source.startsWith("https://")) {
            Button sourceButton = new Button(this);
            sourceButton.setText("Open official source  ↗");
            sourceButton.setTextColor(GREEN);
            sourceButton.setTextSize(12);
            sourceButton.setAllCaps(false);
            sourceButton.setOnClickListener(view -> {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(source)));
                } catch (Exception ignored) {
                    statusText.setText("No browser is available to open this source.");
                }
            });
            card.addView(sourceButton, topMargin(dp(4)));
        } else {
            card.addView(label("No official source is configured for this example.", 11, Color.rgb(135, 94, 31), true), topMargin(dp(8)));
        }
        String verified = match.optString("last_verified_on", "");
        if (!verified.isEmpty()) card.addView(label("Source checked " + verified, 10, MUTED, false), topMargin(dp(5)));
    }

    private void addList(LinearLayout parent, String title, JSONArray items) {
        if (items == null || items.length() == 0) return;
        LinearLayout section = new LinearLayout(this);
        section.setOrientation(LinearLayout.VERTICAL);
        section.setPadding(0, dp(9), 0, 0);
        TextView heading = label(title, 11, INK, true);
        section.addView(heading);
        for (int index = 0; index < items.length(); index++) {
            section.addView(label("•  " + items.optString(index), 11, MUTED, false), topMargin(dp(3)));
        }
        parent.addView(section);
    }

    private void addEligibilityScreening(LinearLayout parent, JSONObject screening) {
        if (screening == null) return;
        String status = screening.optString("status", "needs_check");
        String label = status.equals("no_conflict_found") ? "No conflict found in answered checks"
                : status.equals("possible_conflict") ? "Possible eligibility conflict" : "Needs checking";
        int color = status.equals("no_conflict_found") ? GREEN
                : status.equals("possible_conflict") ? Color.rgb(156, 64, 56) : Color.rgb(139, 101, 28);
        parent.addView(label("Screening: " + label, 11, color, true), topMargin(dp(9)));
        parent.addView(label(screening.optString("summary"), 11, MUTED, false), topMargin(dp(3)));
        JSONArray checks = screening.optJSONArray("checks");
        if (checks == null) return;
        for (int index = 0; index < checks.length(); index++) {
            JSONObject check = checks.optJSONObject(index);
            if (check != null) parent.addView(label("•  " + check.optString("message"), 10, MUTED, false), topMargin(dp(3)));
        }
    }

    private Spinner addSelect(LinearLayout parent, String question, String... options) {
        parent.addView(label(question, 12, INK, true), topMargin(dp(10)));
        Spinner spinner = new Spinner(this);
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, options);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        spinner.setAdapter(adapter);
        spinner.setContentDescription(question);
        parent.addView(spinner, topMargin(dp(4)));
        return spinner;
    }

    private String answer(Spinner spinner) {
        String value = spinner.getSelectedItem().toString();
        if (value.equals("Yes")) return "yes";
        if (value.equals("No")) return "no";
        return "unknown";
    }

    private JSONObject eligibilityAnswers() throws Exception {
        JSONObject answers = new JSONObject();
        answers.put("post_matric_student", answer(postMatricStudent));
        String category = welfareCategory.getSelectedItem().toString();
        answers.put("welfare_category", category.equals("Not sure / skip") ? "unknown" : category);
        String residence = residenceType.getSelectedItem().toString();
        answers.put("residence_type", residence.equals("Not sure / skip") ? "unknown" : residence.toLowerCase(java.util.Locale.ROOT));
        String[] incomeBands = {"unknown", "upto_100k", "100k_150k", "150k_200k", "200k_250k", "250k_300k", "300k_600k", "600k_900k", "over_900k"};
        answers.put("annual_income_band", incomeBands[annualIncomeBand.getSelectedItemPosition()]);
        answers.put("epass_excluded_course_or_admission", answer(epassExcluded));
        String application = applicationType.getSelectedItem().toString();
        answers.put("application_type", application.equals("Not sure / skip") ? "unknown" : application.toLowerCase(java.util.Locale.ROOT));
        answers.put("epass_renewal_requirements_met", answer(renewalRequirements));
        answers.put("bpl_card", answer(bplCard));
        answers.put("cheyutha_coverage_confirmed", answer(cheyuthaCoverage));
        answers.put("owns_pucca_house", answer(ownsPuccaHouse));
        answers.put("prior_housing_benefit", answer(priorHousingBenefit));
        return answers;
    }

    private JSONObject requestJson(String path, String method, JSONObject body) throws Exception {
        if (BuildConfig.API_BASE_URL.isEmpty()) throw new IllegalStateException("Set a deployed HTTPS API URL to use the release app.");
        HttpURLConnection connection = null;
        try {
            URL endpoint = new URL(BuildConfig.API_BASE_URL + path);
            connection = (HttpURLConnection) endpoint.openConnection();
            connection.setRequestMethod(method);
            connection.setConnectTimeout(8000);
            connection.setReadTimeout(12000);
            connection.setRequestProperty("Accept", "application/json");
            if (!csrfToken.isEmpty()) connection.setRequestProperty("X-CSRF-Token", csrfToken);
            if (body != null) {
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                connection.setDoOutput(true);
                try (OutputStream output = connection.getOutputStream()) {
                    output.write(body.toString().getBytes(StandardCharsets.UTF_8));
                }
            }
            int responseCode = connection.getResponseCode();
            InputStream input = responseCode >= 200 && responseCode < 300
                    ? connection.getInputStream() : connection.getErrorStream();
            String responseText = input == null ? "{}" : readAll(input);
            JSONObject response = new JSONObject(responseText);
            csrfToken = response.optString("csrf_token", csrfToken);
            if (responseCode < 200 || responseCode >= 300) {
                throw new IllegalStateException(response.optString("error", "The HelpFlare request failed."));
            }
            return response;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private String readAll(InputStream input) throws Exception {
        try (InputStream source = input; ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[4096];
            int count;
            while ((count = source.read(buffer)) != -1) output.write(buffer, 0, count);
            return output.toString(StandardCharsets.UTF_8.name());
        }
    }

    private TextView label(String text, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextSize(size);
        view.setTextColor(color);
        if (bold) view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return view;
    }

    private GradientDrawable round(int color, int radius) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(radius));
        if (color == Color.WHITE) drawable.setStroke(dp(1), LINE);
        return drawable;
    }

    private LinearLayout.LayoutParams topMargin(int value) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = value;
        return params;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
