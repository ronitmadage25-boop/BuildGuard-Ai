# Preserve Shizuku UserService entry-point constructors invoked via reflection by Shizuku server
-keep class com.buildguardai.mobile_app.recording.RecorderShellService {
    public <init>();
    public <init>(android.content.Context);
}
-keep class * extends com.buildguardai.mobile_app.recording.IRecorderShellService$Stub { *; }
