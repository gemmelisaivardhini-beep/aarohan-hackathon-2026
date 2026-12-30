package in.asr.atlas;

import android.Manifest;
import android.content.Intent;
import android.util.Base64;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.*;
import com.getcapacitor.annotation.*;
import java.io.FileNotFoundException;
import java.util.UUID;

@CapacitorPlugin(
  name = "Field",
  permissions = {
    @Permission(
      alias = "site",
      strings = {
        Manifest.permission.CAMERA,
        Manifest.permission.ACCESS_COARSE_LOCATION,
        Manifest.permission.ACCESS_FINE_LOCATION,
      }
    ),
  }
)
public class FieldPlugin extends Plugin {

  @PluginMethod
  public void enroll(PluginCall c) {
    try {
      c.resolve(
        new JSObject().put(
          "key",
          Base64.encodeToString(
            Vault.keys().getCertificate("atlas-ec").getPublicKey().getEncoded(),
            Base64.NO_WRAP
          )
        )
      );
    } catch (Exception e) {
      c.reject("Device key unavailable");
    }
  }

  @PluginMethod
  public void store(PluginCall c) {
    try {
      Vault.save(
        getContext(),
        "draft_" + c.getString("key"),
        c.getString("value").getBytes("UTF-8")
      );
      c.resolve();
    } catch (Exception e) {
      c.reject("Draft not saved. Check free space.");
    }
  }

  @PluginMethod
  public void load(PluginCall c) {
    try {
      c.resolve(
        new JSObject().put(
          "value",
          new String(
            Vault.load(getContext(), "draft_" + c.getString("key")),
            "UTF-8"
          )
        )
      );
    } catch (FileNotFoundException e) {
      c.resolve(new JSObject());
    } catch (Exception e) {
      c.reject("Protected record unavailable");
    }
  }

  @PluginMethod
  public void part(PluginCall c) {
    try {
      String key =
        "photo_" +
        UUID.fromString(c.getString("id")) +
        "_" +
        c.getInt("number");
      c.resolve(
        new JSObject().put(
          "bytes",
          Base64.encodeToString(Vault.load(getContext(), key), Base64.NO_WRAP)
        )
      );
    } catch (Exception e) {
      c.reject("Protected photo part unavailable");
    }
  }

  @PluginMethod
  public void discard(PluginCall c) {
    String id = UUID.fromString(c.getString("id")).toString();
    for (int n = 0; n < 48; n++) Vault.file(
      getContext(),
      "photo_" + id + "_" + n
    ).delete();
    c.resolve();
  }

  @PluginMethod
  public void capture(PluginCall c) {
    if (
      getPermissionState("site") != PermissionState.GRANTED
    ) requestPermissionForAlias("site", c, "ready");
    else ready(c);
  }

  @PermissionCallback
  private void ready(PluginCall c) {
    if (getPermissionState("site") != PermissionState.GRANTED) {
      c.reject("Allow camera and precise location in Settings");
      return;
    }
    Intent i = new Intent(getActivity(), LensActivity.class);
    for (String key : new String[] {
      "work",
      "report",
      "user",
      "permit",
      "viewpoint",
      "component",
      "hint",
      "guide",
    })
      i.putExtra(key, c.getString(key, ""));
    startActivityForResult(c, i, "captured");
  }

  @ActivityCallback
  private void captured(PluginCall c, ActivityResult r) {
    if (c == null) return;
    try {
      if (r.getResultCode() != android.app.Activity.RESULT_OK) {
        c.reject("Capture cancelled");
        return;
      }
      c.resolve(new JSObject(r.getData().getStringExtra("proof")));
    } catch (Exception e) {
      c.reject("Camera failed. Please retake.");
    }
  }
}
