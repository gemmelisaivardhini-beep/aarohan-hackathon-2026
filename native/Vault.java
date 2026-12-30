package in.asr.atlas;

import android.content.Context;
import android.security.keystore.*;
import android.util.AtomicFile;
import java.io.*;
import java.security.*;
import java.security.spec.ECGenParameterSpec;
import java.util.Arrays;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;

final class Vault {

  static synchronized KeyStore keys() throws Exception {
    KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
    ks.load(null);
    if (!ks.containsAlias("atlas-aes")) {
      KeyGenerator g = KeyGenerator.getInstance("AES", "AndroidKeyStore");
      g.init(
        new KeyGenParameterSpec.Builder(
          "atlas-aes",
          KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT
        )
          .setBlockModes("GCM")
          .setEncryptionPaddings("NoPadding")
          .setKeySize(256)
          .build()
      );
      g.generateKey();
    }
    if (!ks.containsAlias("atlas-ec")) {
      KeyPairGenerator g = KeyPairGenerator.getInstance(
        "EC",
        "AndroidKeyStore"
      );
      g.initialize(
        new KeyGenParameterSpec.Builder("atlas-ec", KeyProperties.PURPOSE_SIGN)
          .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
          .setDigests("SHA-256")
          .build()
      );
      g.generateKeyPair();
    }
    return ks;
  }

  static AtomicFile file(Context c, String k) {
    if (
      !k.matches("[A-Za-z0-9_-]{1,170}")
    ) throw new IllegalArgumentException();
    return new AtomicFile(new File(c.getNoBackupFilesDir(), k));
  }

  static synchronized void save(Context c, String k, byte[] data)
    throws Exception {
    Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(Cipher.ENCRYPT_MODE, keys().getKey("atlas-aes", null));
    cipher.updateAAD(k.getBytes("UTF-8"));
    AtomicFile f = file(c, k);
    FileOutputStream out = f.startWrite();
    try {
      out.write(cipher.getIV());
      out.write(cipher.doFinal(data));
      f.finishWrite(out);
    } catch (Exception e) {
      f.failWrite(out);
      throw e;
    }
  }

  static synchronized byte[] load(Context c, String k) throws Exception {
    byte[] b = file(c, k).readFully();
    Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
    cipher.init(
      Cipher.DECRYPT_MODE,
      keys().getKey("atlas-aes", null),
      new GCMParameterSpec(128, Arrays.copyOf(b, 12))
    );
    cipher.updateAAD(k.getBytes("UTF-8"));
    return cipher.doFinal(b, 12, b.length - 12);
  }
}
