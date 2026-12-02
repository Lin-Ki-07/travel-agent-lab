package lab.travelagent.mobile;

import android.os.Bundle;
import android.view.WindowManager;
import com.journeyapps.barcodescanner.CaptureActivity;

/** No screenshots or saved camera frames during private pairing. */
public class PairCaptureActivity extends CaptureActivity {
    @Override public void onCreate(Bundle state) {
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        super.onCreate(state);
    }
}
