package androidx.core.content;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;

/**
 * Minimal FileProvider shim for IF DAY's in-app APK update.
 *
 * Qt calls androidx.core.content.FileProvider.getUriForFile() from
 * QDesktopServices on Android 7+. The original Kivy/PySide Android
 * deployment did not package AndroidX, so this tiny provider serves only
 * the downloaded update APK from <filesDir>/app/updates.
 */
public class FileProvider extends ContentProvider {
    private static final String UPDATE_DIR = "app/updates";

    public static Uri getUriForFile(Context context, String authority, File file) {
        if (file == null) {
            return null;
        }
        return new Uri.Builder()
                .scheme("content")
                .authority(authority)
                .appendPath(file.getName())
                .build();
    }

    private File updateFile(Uri uri) throws FileNotFoundException {
        String name = uri.getLastPathSegment();
        if (name == null || name.isEmpty() || name.contains("..")) {
            throw new FileNotFoundException("Invalid update file name");
        }
        Context context = getContext();
        if (context == null) {
            throw new FileNotFoundException("No context");
        }
        File file = new File(new File(context.getFilesDir(), UPDATE_DIR), name);
        if (!file.isFile()) {
            throw new FileNotFoundException("Update file not found: " + file);
        }
        return file;
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        return ParcelFileDescriptor.open(updateFile(uri), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override
    public String getType(Uri uri) {
        return "application/vnd.android.package-archive";
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection,
                        String[] selectionArgs, String sortOrder) {
        String name = uri.getLastPathSegment();
        long size = 0;
        try {
            size = updateFile(uri).length();
        } catch (FileNotFoundException ignored) {
        }
        if (projection == null) {
            projection = new String[] { OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE };
        }
        String[] columns = new String[projection.length];
        Object[] values = new Object[projection.length];
        for (int i = 0; i < projection.length; i++) {
            columns[i] = projection[i];
            if (OpenableColumns.DISPLAY_NAME.equals(projection[i])) {
                values[i] = name;
            } else if (OpenableColumns.SIZE.equals(projection[i])) {
                values[i] = size;
            } else {
                values[i] = null;
            }
        }
        MatrixCursor cursor = new MatrixCursor(columns, 1);
        cursor.addRow(values);
        return cursor;
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        return null;
    }

    @Override
    public int delete(Uri uri, String selection, String[] selectionArgs) {
        return 0;
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] selectionArgs) {
        return 0;
    }
}
