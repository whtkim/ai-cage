#import <AppKit/AppKit.h>

// One user-initiated operation, not a background clipboard watcher.
static NSArray *readFiles(NSPasteboard *board) {
    NSArray *urls = [board readObjectsForClasses:@[[NSURL class]]
        options:@{NSPasteboardURLReadingFileURLsOnlyKey: @YES}];
    NSMutableArray *paths = [NSMutableArray array];
    for (NSURL *url in urls) {
        if (url.isFileURL && (!url.host.length || [url.host isEqual:@"localhost"]))
            [paths addObject:url.path];
    }
    return paths;
}
static BOOL writeFiles(NSPasteboard *board, NSArray *paths) {
    if (![paths isKindOfClass:[NSArray class]] || !paths.count) return NO;
    NSMutableArray *urls = [NSMutableArray array];
    for (NSString *path in paths) {
        if (![path isKindOfClass:[NSString class]] || !path.isAbsolutePath) return NO;
        [urls addObject:[NSURL fileURLWithPath:path]];
    }
    [board clearContents];
    return [board writeObjects:urls];
}
int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc != 2) return 2;
        if (!strcmp(argv[1], "test")) {
            NSPasteboard *board = [NSPasteboard pasteboardWithUniqueName];
            NSArray *sample = @[@"/tmp/AICage 中文.txt", @"/tmp/a b.png"];
            BOOL ok = writeFiles(board, sample) && [readFiles(board) isEqual:sample];
            [board releaseGlobally];
            return ok ? 0 : 1;
        }
        if (!strcmp(argv[1], "read")) {
            NSData *json = [NSJSONSerialization dataWithJSONObject:readFiles(NSPasteboard.generalPasteboard) options:0 error:nil];
            if (!json) return 1;
            [NSFileHandle.fileHandleWithStandardOutput writeData:json];
            return 0;
        }
        if (!strcmp(argv[1], "write")) {
            NSData *json = [NSFileHandle.fileHandleWithStandardInput readDataToEndOfFile];
            return writeFiles(NSPasteboard.generalPasteboard,[NSJSONSerialization JSONObjectWithData:json options:0 error:nil]) ? 0 : 1;
        }
        return 2;
    }
}
