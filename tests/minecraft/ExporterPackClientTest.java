package dev.capsulearena.test;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.mojang.blaze3d.platform.GlStateManager;
import com.mojang.blaze3d.platform.NativeImage;
import dev.capsulearena.CapsuleArena;
import net.minecraft.client.Minecraft;
import net.minecraft.client.resources.sounds.SimpleSoundInstance;
import net.minecraft.client.resources.sounds.SoundInstance;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.sounds.SoundEvent;
import net.neoforged.neoforge.client.event.sound.PlaySoundSourceEvent;
import net.neoforged.neoforge.common.NeoForge;
import org.lwjgl.opengl.GL11;
import org.lwjgl.system.MemoryUtil;

import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Consumer;

/** Optional in-game witness for the standalone exporter's actual resource packs. */
public final class ExporterPackClientTest {
    public static final String SCENARIO = "runtime_render_exporter_pack";
    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().create();
    private static final List<Map<String, Object>> TEXTURES = new ArrayList<>();
    private static final List<Map<String, Object>> SOUND_RESOURCES = new ArrayList<>();
    private static final Map<SoundInstance, String> VOICES = new ConcurrentHashMap<>();
    private static final Map<String, Map<String, Object>> PLAYED = new ConcurrentHashMap<>();
    private static final Consumer<PlaySoundSourceEvent> SOUND_LISTENER = event -> {
        var voice = event.getSound();
        String expected = VOICES.get(voice);
        if (expected != null) {
            PLAYED.put(voice.getLocation().toString(), Map.of(
                    "file", voice.getSound().getPath().toString(), "expectedFile", expected,
                    "openAlPlaying", event.getChannel().playing()));
        }
    };
    private static boolean registered;
    private static boolean started;
    private static int ticks;
    private static Path receipt;

    private ExporterPackClientTest() {}

    public static Integer tick() {
        Minecraft mc = Minecraft.getInstance();
        try {
            if (++ticks > 180) return finish("Timed out waiting for OpenAL sources");
            if (!started) {
                started = true;
                var manifest = JsonParser.parseString(Files.readString(
                        Path.of(System.getenv("CAPSULE_EXPORT_TEST_SPEC")))).getAsJsonObject();
                NeoForge.EVENT_BUS.addListener(SOUND_LISTENER);
                registered = true;
                for (var value : manifest.getAsJsonArray("assets")) {
                    var row = value.getAsJsonObject();
                    var id = ResourceLocation.parse(row.get("resource").getAsString());
                    String pack = row.get("pack").getAsString();
                    var resource = mc.getResourceManager().getResourceOrThrow(id);
                    require(pack.equals(resource.sourcePackId()), "Wrong resource pack for " + id + ": " + resource.sourcePackId());
                    byte[] raw;
                    try (var input = resource.open()) {
                        raw = input.readAllBytes();
                    }
                    String sha = sha256(raw);
                    require(row.get("sha256").getAsString().equals(sha), "Loaded bytes differ for " + id);
                    if (row.get("kind").getAsString().equals("texture")) {
                        try (var image = NativeImage.read(new java.io.ByteArrayInputStream(raw))) {
                            checkGpu(mc, id, image);
                            TEXTURES.add(Map.of(
                                    "resource", id.toString(), "pack", pack, "sha256", sha,
                                    "width", image.getWidth(), "height", image.getHeight(),
                                    "allGpuPixelsMatched", true));
                        }
                    } else {
                        var event = ResourceLocation.parse(row.get("event").getAsString());
                        require(mc.getSoundManager().getSoundEvent(event) != null, "Sound event absent: " + event);
                        var voice = SimpleSoundInstance.forUI(SoundEvent.createVariableRangeEvent(event), 1f, 1f);
                        SOUND_RESOURCES.add(Map.of("resource", id.toString(), "pack", pack, "sha256", sha,
                                "event", event.toString()));
                        VOICES.put(voice, id.toString());
                        mc.getSoundManager().play(voice);
                    }
                }
                require(!TEXTURES.isEmpty() && !VOICES.isEmpty(), "Texture and sound witnesses are required");
            }
            if (PLAYED.size() < VOICES.size()) return null;
            for (var sound : PLAYED.values()) {
                require(sound.get("file").equals(sound.get("expectedFile")), "Sound resolved to a different media file");
                require(Boolean.TRUE.equals(sound.get("openAlPlaying")), "Sound did not start in OpenAL");
            }
            return finish("");
        } catch (Exception error) {
            return finish(error.toString());
        }
    }

    private static void checkGpu(Minecraft mc, ResourceLocation id, NativeImage expected) {
        int previous = GL11.glGetInteger(GL11.GL_TEXTURE_BINDING_2D);
        int oldAlignment = GL11.glGetInteger(GL11.GL_PACK_ALIGNMENT);
        int[] pixels = expected.getPixelsRGBA();
        var bytes = MemoryUtil.memAlloc(Math.multiplyExact(pixels.length, 4)).order(ByteOrder.LITTLE_ENDIAN);
        try {
            mc.getTextureManager().bindForSetup(id);
            int width = GL11.glGetTexLevelParameteri(GL11.GL_TEXTURE_2D, 0, GL11.GL_TEXTURE_WIDTH);
            int height = GL11.glGetTexLevelParameteri(GL11.GL_TEXTURE_2D, 0, GL11.GL_TEXTURE_HEIGHT);
            require(width == expected.getWidth() && height == expected.getHeight(), "GPU dimensions differ for " + id);
            GL11.glPixelStorei(GL11.GL_PACK_ALIGNMENT, 1);
            GL11.glGetTexImage(GL11.GL_TEXTURE_2D, 0, GL11.GL_RGBA, GL11.GL_UNSIGNED_BYTE, bytes);
            for (int i = 0; i < pixels.length; i++) {
                require(bytes.getInt(i * 4) == pixels[i], "GPU pixels differ for " + id + " at " + i);
            }
        } finally {
            MemoryUtil.memFree(bytes);
            GL11.glPixelStorei(GL11.GL_PACK_ALIGNMENT, oldAlignment);
            GlStateManager._bindTexture(previous);
        }
    }

    private static Integer finish(String failure) {
        try {
            var root = projectRoot();
            String session = System.getenv("MINECRAFT_MOD_TEST_SESSION_ID");
            receipt = root.resolve("run/exporter-pack-proof-" + session + ".json");
            var result = new JsonObject();
            result.addProperty("sessionId", session);
            result.addProperty("passed", failure.isEmpty());
            result.addProperty("failure", failure);
            result.add("textures", GSON.toJsonTree(TEXTURES));
            result.add("soundResources", GSON.toJsonTree(SOUND_RESOURCES));
            result.add("played", GSON.toJsonTree(PLAYED));
            Files.writeString(receipt, GSON.toJson(result) + "\n");
        } catch (Exception error) {
            CapsuleArena.LOGGER.error("[Exporter pack] Could not write evidence", error);
            return 1;
        } finally {
            cleanup();
        }
        if (!failure.isEmpty()) {
            CapsuleArena.LOGGER.error("[Exporter pack] {}", failure);
            return 1;
        }
        CapsuleArena.LOGGER.info("[Exporter pack] validated {} GPU textures and {} OpenAL starts", TEXTURES.size(), PLAYED.size());
        return 0;
    }

    public static void cleanup() {
        var manager = Minecraft.getInstance().getSoundManager();
        for (var voice : VOICES.keySet()) manager.stop(voice);
        VOICES.clear();
        if (registered) {
            NeoForge.EVENT_BUS.unregister(SOUND_LISTENER);
            registered = false;
        }
    }

    public static List<JsonObject> artifacts() {
        if (receipt == null) return List.of();
        try {
            var artifact = new JsonObject();
            artifact.addProperty("path", projectRoot().relativize(receipt).toString().replace('\\', '/'));
            artifact.addProperty("sha256", sha256(Files.readAllBytes(receipt)));
            artifact.addProperty("kind", "exported-pack-client-proof");
            return List.of(artifact);
        } catch (Exception error) {
            throw new IllegalStateException("Could not bind the client pack evidence", error);
        }
    }

    private static Path projectRoot() {
        return Path.of(System.getProperty(ArenaScenarioTests.PROJECT_ROOT_PROP)).toAbsolutePath().normalize();
    }

    private static String sha256(byte[] data) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(data));
    }

    private static void require(boolean valid, String message) {
        if (!valid) throw new IllegalStateException(message);
    }
}
