package org.crosscheck.app;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Insets;
import android.os.Build;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;

final class Screen {
    private Screen() {}

    /** Keeps content clear of the status bar, navigation bar, camera cutout and keyboard. */
    static void fitInsideSystemBars(Activity activity, View root, int color) {
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets space = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(space.left, space.top, space.right, space.bottom);
                return WindowInsets.CONSUMED;
            }
            view.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets.consumeSystemWindowInsets();
        });
        setBarColor(activity, root, color);
    }

    @SuppressWarnings("deprecation")
    static void setBarColor(Activity activity, View root, int color) {
        root.setBackgroundColor(color);
        activity.getWindow().setStatusBarColor(color);
        activity.getWindow().setNavigationBarColor(color);
        boolean light = Color.luminance(color) > 0.4;
        // The next launch screen is as light or dark as the look in use.
        if (Build.VERSION.SDK_INT >= 31) activity.getSplashScreen().setSplashScreenTheme(light ? R.style.App : R.style.App_DarkLaunch);
        if (Build.VERSION.SDK_INT >= 30) {
            int dark = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            WindowInsetsController controller = activity.getWindow().getInsetsController();
            if (controller != null) controller.setSystemBarsAppearance(light ? dark : 0, dark);
        } else {
            activity.getWindow().getDecorView().setSystemUiVisibility(
                light ? View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR : 0);
        }
    }
}
