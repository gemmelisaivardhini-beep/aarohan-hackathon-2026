package in.asr.atlas;

import android.annotation.SuppressLint;
import android.content.Intent;
import android.graphics.*;
import android.location.*;
import android.os.*;
import android.util.Base64;
import android.view.*;
import android.widget.*;
import androidx.appcompat.app.AppCompatActivity;
import androidx.camera.core.*;
import androidx.camera.lifecycle.ProcessCameraProvider;
import androidx.camera.view.PreviewView;
import androidx.core.content.ContextCompat;
import java.io.ByteArrayOutputStream;
import java.security.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.JSONObject;

public final class LensActivity
  extends AppCompatActivity
  implements LocationListener {

  private LocationManager manager;
  private Location fix;
  private TextView message;
  private Button shutter;
  private ImageCapture capture;
  private final ExecutorService executor = Executors.newSingleThreadExecutor();

  private String extra(String k) {
    return getIntent().getStringExtra(k);
  }

  @SuppressLint("MissingPermission")
  @Override
  public void onCreate(Bundle state) {
    super.onCreate(state);
    getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    FrameLayout layout = new FrameLayout(this);
    PreviewView preview = new PreviewView(this);
    layout.addView(preview);
    ImageView ghost = new ImageView(this);
    ghost.setScaleType(ImageView.ScaleType.CENTER_CROP);
    ghost.setAlpha(.32f);
    layout.addView(ghost);
    LinearLayout controls = new LinearLayout(this);
    controls.setOrientation(LinearLayout.VERTICAL);
    message = new TextView(this);
    message.setTextColor(Color.WHITE);
    message.setBackgroundColor(0xBB063C40);
    message.setTextSize(18);
    message.setPadding(26, 28, 24, 24);
    message.setText(
      "Waiting for precise GPS. Move outdoors and enable location."
    );
    controls.addView(message);
    CheckBox guide = new CheckBox(this);
    guide.setText("Show previous accepted view");
    guide.setTextColor(Color.WHITE);
    guide.setBackgroundColor(0x99000000);
    guide.setChecked(true);
    guide.setOnCheckedChangeListener((b, v) ->
      ghost.setVisibility(v ? View.VISIBLE : View.INVISIBLE)
    );
    try {
      byte[] data = Base64.decode(
        new String(Vault.load(this, "draft_" + extra("guide")), "UTF-8"),
        Base64.DEFAULT
      );
      ghost.setImageBitmap(BitmapFactory.decodeByteArray(data, 0, data.length));
      controls.addView(guide);
    } catch (Exception ignored) {}
    layout.addView(controls, new FrameLayout.LayoutParams(-1, -2, Gravity.TOP));
    shutter = new Button(this);
    shutter.setTextSize(20);
    shutter.setText("Capture • ఫోటో తీయండి");
    shutter.setEnabled(false);
    shutter.setOnClickListener(v -> snap());
    FrameLayout.LayoutParams params = new FrameLayout.LayoutParams(
      -1,
      205,
      Gravity.BOTTOM
    );
    params.setMargins(45, 0, 45, 65);
    layout.addView(shutter, params);
    setContentView(layout);
    manager = (LocationManager) getSystemService(LOCATION_SERVICE);
    try {
      manager.requestLocationUpdates(
        LocationManager.GPS_PROVIDER,
        1000,
        0,
        this
      );
    } catch (Exception e) {
      message.setText("Precise GPS unavailable. Check permissions.");
    }
    var future = ProcessCameraProvider.getInstance(this);
    future.addListener(
      () -> {
        try {
          ProcessCameraProvider provider = future.get();
          Preview live = new Preview.Builder().build();
          live.setSurfaceProvider(preview.getSurfaceProvider());
          capture = new ImageCapture.Builder()
            .setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
            .setTargetResolution(new android.util.Size(1920, 1440))
            .build();
          provider.bindToLifecycle(
            this,
            CameraSelector.DEFAULT_BACK_CAMERA,
            live,
            capture
          );
        } catch (Exception e) {
          message.setText("Rear camera unavailable");
          capture = null;
        }
      },
      ContextCompat.getMainExecutor(this)
    );
  }

  boolean busy = false;

  @Override
  public void onLocationChanged(Location l) {
    if (busy || !l.hasAccuracy() || l.isFromMockProvider()) return;
    fix = l;
    message.setText(
      extra("component") +
        " • " +
        extra("viewpoint") +
        "\n" +
        extra("hint") +
        "\nGPS ±" +
        Math.round(l.getAccuracy()) +
        " m • Avoid faces and documents"
    );
    shutter.setEnabled(capture != null);
  }

  @Override
  public void onStatusChanged(String s, int n, Bundle b) {}

  @Override
  public void onProviderEnabled(String s) {}

  @Override
  public void onProviderDisabled(String s) {
    fix = null;
    shutter.setEnabled(false);
    message.setText("Enable GPS to continue");
  }

  @Override
  protected void onDestroy() {
    if (manager != null) manager.removeUpdates(this);
    executor.shutdown();
    super.onDestroy();
  }

  private void failed() {
    runOnUiThread(() -> {
      busy = false;
      message.setText("Retake with a fresh GPS fix");
    });
  }

  private void snap() {
    final Location loc = fix;
    long instant = System.currentTimeMillis();
    if (
      loc == null ||
      SystemClock.elapsedRealtimeNanos() - loc.getElapsedRealtimeNanos() >
      30000000000L
    ) {
      failed();
      return;
    }
    busy = true;
    shutter.setEnabled(false);
    ByteArrayOutputStream stream = new ByteArrayOutputStream();
    capture.takePicture(
      new ImageCapture.OutputFileOptions.Builder(stream).build(),
      executor,
      new ImageCapture.OnImageSavedCallback() {
        @Override
        public void onError(ImageCaptureException error) {
          failed();
        }

        @Override
        public void onImageSaved(ImageCapture.OutputFileResults r) {
          try {
            final byte[] jpeg = stream.toByteArray();
            String id = UUID.randomUUID().toString();
            JSONObject m = new JSONObject();
            for (String k : new String[] {
              "user",
              "permit",
              "work",
              "report",
              "component",
              "viewpoint",
            })
              m.put(k, extra(k));
            StringBuilder sha = new StringBuilder();
            for (byte b : MessageDigest.getInstance("SHA-256").digest(jpeg))
              sha.append(String.format(Locale.ROOT, "%02x", b & 255));
            m
              .put("sha", sha.toString())
              .put("id", id)
              .put("captured", instant)
              .put("lat", loc.getLatitude())
              .put("lon", loc.getLongitude())
              .put("accuracy", loc.getAccuracy())
              .put("fix", loc.getTime());
            Signature sig = Signature.getInstance("SHA256withECDSA");
            sig.initSign((PrivateKey) Vault.keys().getKey("atlas-ec", null));
            sig.update(m.toString().getBytes("UTF-8"));
            int count = 0;
            for (int off = 0; off < jpeg.length; off += 393216) {
              Vault.save(
                LensActivity.this,
                "photo_" + id + "_" + count,
                Arrays.copyOfRange(
                  jpeg,
                  off,
                  Math.min(jpeg.length, off + 393216)
                )
              );
              count++;
            }
            JSONObject proof = new JSONObject()
              .put("payload", m.toString())
              .put(
                "signature",
                Base64.encodeToString(sig.sign(), Base64.NO_WRAP)
              )
              .put("parts", count);
            runOnUiThread(() -> {
              setResult(
                RESULT_OK,
                new Intent().putExtra("proof", proof.toString())
              );
              finish();
            });
          } catch (Exception e) {
            failed();
          }
        }
      }
    );
  }
}
